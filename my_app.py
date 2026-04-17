from ryu.base import app_manager
from ryu.controller import ofp_event
from ryu.controller.handler import set_ev_cls
from ryu.controller.handler import CONFIG_DISPATCHER, MAIN_DISPATCHER
from ryu.ofproto import ofproto_v1_0

from ryu.lib import hub
from ryu.lib.mac import haddr_to_bin
from ryu.lib.packet import packet, ethernet, ether_types
from ryu.topology.api import get_switch, get_link, get_host

import csv
import os
from time import time
from datetime import datetime

class MyApp(app_manager.RyuApp):
    OFP_VERSIONS = [ofproto_v1_0.OFP_VERSION]
    
    PROBE_ETH_TYPE = 0x07c3   
    PROBE_DST      = '00:00:00:00:00:02'
    PROBE_DST2      = '00:00:00:00:00:03'   
    PROBE_PERIOD   = 3             

    def __init__(self, *args, **kwargs):
        super(MyApp, self).__init__(*args, **kwargs)
        self.mac_to_port = {}
        self.datapaths = {}
        
        self.num_switches = 3
        self.state_change_count = 0
        self.lldp_done = False
        
        self.probe_send_times  = {}   
        self.seq = 0    
        self.probe_send_times2  = {}   
        self.seq2 = 0           	
 
        self.link_status = {
            's1-s2': 'up',
            's2-s3': 'up'
        }
        self.t_latency = None
        self.t_latency2 = None
        self.t_timestamp = None
        self.series_latency =[]
        self.series_latency2 =[]
        self.threshold = 20
        self.threshold2 = 1
        self.detect = False
        self.prevent_done = False
        self.csv_file = "/home/hoangle/csvfile/monitor.csv"
        
        self.monitor_thread = hub.spawn(self.monitor)
        
        # Check if file exists to write header
        if not os.path.exists(self.csv_file):
            with open(self.csv_file, mode='w', newline='') as file:
                writer = csv.writer(file)
                writer.writerow(['Timestamp', 'Latency s1-s2', 'Latency s2-s3'])

    # Hàm giám sát topo
    def monitor(self):
        while True:
            hub.sleep(self.PROBE_PERIOD) 
            if self.lldp_done:
                datapath_s1 = self.datapaths.get(1)
                if datapath_s1 and self.link_status['s1-s2'] == 'up':
                    # self.logger.info("Gửi probe từ s1 qua s2")
                    mac_src = '00:00:00:00:%02x:%02x' % (self.seq // 256, self.seq % 256)
                    self.send_packet(datapath_s1, out_port = 2, mac_src = mac_src, mac_dst = self.PROBE_DST, probe_send_times = self.probe_send_times)
                    self.seq += 1
                
                hub.sleep(1)
                
                datapath_s2 = self.datapaths.get(2)
                if datapath_s2 and self.link_status['s2-s3'] == 'up':
                    # self.logger.info("Gửi probe từ s2 qua s3")
                    mac_src2 = '00:00:00:%02x:%02x:00' % (self.seq2 // 256, self.seq2 % 256)
                    self.send_packet(datapath_s2, out_port = 3, mac_src = mac_src2, mac_dst = self.PROBE_DST2, probe_send_times = self.probe_send_times2)
                    self.seq2 += 1
                
            hub.sleep(1)
                
            # Lưu vào file csv
            if self.t_latency is not None or self.t_latency2 is not None:                  
                if self.t_latency is None: self.t_latency = 0
                if self.t_latency2 is None: self.t_latency2 = 0
                
                try:
                    with open(self.csv_file, mode='a', newline='') as file:
                        writer = csv.writer(file)
                        writer.writerow([
                            self.t_timestamp if self.t_timestamp else datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                            f"{self.t_latency:.3f}" ,
                            f"{self.t_latency2:.3f}"
                        ])
                except IOError as e:
                    self.logger.error("Failed to write to CSV file: %s", e)
                    
                self.logger.info("\nLatency s1-s2: %.3f ms", self.t_latency)
                self.logger.info("Latency s2-s3: %.3f ms", self.t_latency2)
                    
                self.series_latency.append(self.t_latency)
                self.series_latency2.append(self.t_latency2)

                # Reset tempoary variables
                self.t_latency = None
                self.t_latency2 = None
                self.t_timestamp = None
                
            hub.sleep(1)
            
            self.detection()
            
            if self.detect and not self.prevent_done:
                self.prevent()
    
    # Hàm phát hiện tấn công
    def detection(self):      
        if len(self.series_latency) > 5:
            self.series_latency.pop(0)
        if len(self.series_latency2) > 5:
            self.series_latency2.pop(0)
            
        if len(self.series_latency) == 5 and len(self.series_latency2) == 5:
            tong_latency = sum(self.series_latency)
            tong_latency2 = sum(self.series_latency2)
            if (tong_latency + tong_latency2) > self.threshold:
                self.logger.warning("Latency increased abnormally! Topology Poisoning Attack!!!")
                if tong_latency > tong_latency2 + self.threshold2:
                    self.logger.warning("Link between s1-s2 had problems!")
                    self.link_status['s1-s2'] = 'down'
                    self.detect = True
                elif tong_latency2 > tong_latency + self.threshold2:
                    self.logger.warning("Link between s2-s3 had problems!")
                    self.link_status['s2-s3'] = 'down'
                    self.detect = True
                # elif (tong_latency + tong_latency2) > 2 * self.threshold:
                    # self.logger.warning("Both links had problems!")
                    # self.link_status['s1-s2'] == 'down'
                    # self.link_status['s2-s3'] == 'down'
                else:
                    self.logger.warning("Link between switches had problems!")
    
    # Hàm ngăn chặn tấn công
    def prevent(self): 
        hub.sleep(1)
        s1 = self.datapaths.get(1)
        s2 = self.datapaths.get(2)
        s3 = self.datapaths.get(3)
        
        if self.link_status['s1-s2'] == 'down':
            self.logger.warning("\nPreventing attack on link s1-s2...")
            self.delete_flows(s1, 2)
            self.delete_flows(s2, 2)
        if self.link_status['s2-s3'] == 'down':
            self.logger.warning("\nPreventing attack on link s2-s3...")
            self.delete_flows(s2, 3)
            self.delete_flows(s3, 2)
        self.prevent_done = True
        
    # Hàm lấy thông tin topology mạng ban đầu
    def get_topology(self):
        hub.sleep(3)   
        switch_list = get_switch(self, None)
        self.switches = [switch.dp.id for switch in switch_list]
        links_list = get_link(self, None)
        self.links = [(link.src.dpid, link.dst.dpid, {'port': link.src.port_no}) for link in links_list]
        host_list = get_host(self, None)
        self.hosts = [(host.mac, host.port.dpid, {'port': host.port.port_no}) for host in host_list]
        
        self.logger.info("\nSwitches %s", self.switches)
        self.logger.info("Links %s", self.links)
        self.logger.info("Hosts %s \n", self.hosts)
        self.install_flows()

    # Hàm install một số flow ban đầu
    def install_flows(self):
        for dpid, datapath in self.datapaths.items():
            ofp = datapath.ofproto
            ofp_parser = datapath.ofproto_parser
            
            # Ghi đè flow LLDP
            match1 = ofp_parser.OFPMatch(dl_dst=haddr_to_bin("01:80:c2:00:00:0e"), dl_type = 0x88cc)
            mod1 = ofp_parser.OFPFlowMod(
                datapath=datapath, match=match1, cookie=0,
                command=ofp.OFPFC_ADD, idle_timeout=0, hard_timeout=0,
                priority=65535,
                flags=ofp.OFPFF_SEND_FLOW_REM, actions=[])
            datapath.send_msg(mod1)
            
            # Chặn multicast
            match2 = ofp_parser.OFPMatch(dl_type = 0x86DD)
            mod2 = ofp_parser.OFPFlowMod(
                datapath=datapath, match=match2, cookie=0,
                command=ofp.OFPFC_ADD, idle_timeout=0, hard_timeout=0,
                priority=65535,
                flags=ofp.OFPFF_SEND_FLOW_REM, actions=[])
            datapath.send_msg(mod2)
            
            # Flow rule gửi lên controller
            if dpid == 2:
                match = ofp_parser.OFPMatch(dl_type=self.PROBE_ETH_TYPE)
                actions = [ofp_parser.OFPActionOutput(ofp.OFPP_CONTROLLER)]
                mod = ofp_parser.OFPFlowMod(
                    datapath=datapath, match=match, cookie=0,
                    command=ofp.OFPFC_ADD, idle_timeout=0, hard_timeout=0,
                    priority=65535,
                    flags=ofp.OFPFF_SEND_FLOW_REM, actions=actions)
                datapath.send_msg(mod)
                
            if dpid == 3:
                match = ofp_parser.OFPMatch(dl_type=self.PROBE_ETH_TYPE)
                actions = [ofp_parser.OFPActionOutput(ofp.OFPP_CONTROLLER)]
                mod = ofp_parser.OFPFlowMod(
                    datapath=datapath, match=match, cookie=0,
                    command=ofp.OFPFC_ADD, idle_timeout=0, hard_timeout=0,
                    priority=65535,
                    flags=ofp.OFPFF_SEND_FLOW_REM, actions=actions)
                datapath.send_msg(mod)
    
    # Hàm delete flow
    def delete_flows(self, datapath, port_no):
        ofp = datapath.ofproto
        ofp_parser = datapath.ofproto_parser
        
        # Xóa các flow trên cổng  (nếu có)
        match = ofp_parser.OFPMatch()
        mod = ofp_parser.OFPFlowMod(
            datapath=datapath, match=match,
            command=ofp.OFPFC_DELETE,
            out_port = port_no)
        datapath.send_msg(mod)
        self.logger.info("Deleted all flows on switch %s port %d", datapath.id, port_no)
        
        # Chặn flow từ datapath và cổng
        match1 = ofp_parser.OFPMatch(in_port=port_no)
        mod1 = ofp_parser.OFPFlowMod(
            datapath=datapath, match=match1, cookie=0,
            command=ofp.OFPFC_ADD, idle_timeout=0, hard_timeout=0,
            priority=65535,
            flags=ofp.OFPFF_SEND_FLOW_REM, actions=[])
        datapath.send_msg(mod1)
        self.logger.info("Blocked traffic on switch %s port %d\n", datapath.id, port_no)
    
    # Hàm gửi gói tin theo chu kỳ
    def send_packet(self, dp, out_port, mac_src, mac_dst, probe_send_times):
        ofp = dp.ofproto
        ofp_parser = dp.ofproto_parser

        # Ethernet packet 
        eth = ethernet.ethernet(dst=mac_dst, src=mac_src, ethertype=self.PROBE_ETH_TYPE)
        pkt = packet.Packet()
        pkt.add_protocol(eth)
        pkt.serialize()

        probe_send_times[mac_src] = time()
        
        # PacketOut
        actions = [ofp_parser.OFPActionOutput(out_port)]
        out = ofp_parser.OFPPacketOut(
            datapath=dp,
            buffer_id=ofp.OFP_NO_BUFFER,
            in_port=ofp.OFPP_NONE,
            actions=actions,
            data=pkt.data
        )
        dp.send_msg(out)
        # self.logger.info("Sent packet from switch %s to port 2", dp.id)
    
    # Hàm hiển thị thông tin ban đầu    
    @set_ev_cls(ofp_event.EventOFPStateChange, MAIN_DISPATCHER)
    def state_change_handler(self, ev):
        datapath = ev.datapath
        if ev.state == MAIN_DISPATCHER:
            if self.state_change_count < self.num_switches:
                if datapath.id not in self.datapaths:
                    self.datapaths[datapath.id] = datapath
                    self.logger.info("Register datapath: %016x", datapath.id)
                    self.state_change_count += 1
        
            if not self.lldp_done and self.state_change_count == self.num_switches:
                self.get_topology()
                self.lldp_done = True

    # Hàm xử lý packetin ở controller
    @set_ev_cls(ofp_event.EventOFPPacketIn, MAIN_DISPATCHER)
    def packet_in_handler(self, ev):
        msg = ev.msg
        datapath = msg.datapath
        in_port = msg.in_port
        ofp = datapath.ofproto
        ofp_parser = datapath.ofproto_parser

        pkt = packet.Packet(msg.data)
        eth = pkt.get_protocol(ethernet.ethernet)
        # self.logger.info("PacketIn from switch %s, in_port %s, ethernet %s", datapath.id, in_port, eth)

        # ignore lldp packet (control plane) as data plane packet
        if eth.ethertype == ether_types.ETH_TYPE_LLDP:
            return
            
        src = eth.src
        dst = eth.dst
        
        if dst.startswith("33:33:"):  # IPv6 multicast
            return
        
        dpid = datapath.id
        self.mac_to_port.setdefault(dpid, {})
        self.mac_to_port[dpid][src] = in_port
        # self.logger.info("PacketIn from switch %s, in_port %s, dst %s", dpid, in_port, dst)
        
        if eth.ethertype == self.PROBE_ETH_TYPE:
            # self.logger.info("PacketIn from switch %s, in_port %s, dst %s", dpid, in_port, dst)
            now = time()
            timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            
            if dst in self.mac_to_port[dpid]:
                out_port = self.mac_to_port[dpid][dst]
                actions = [ofp_parser.OFPActionOutput(out_port)]
            else:
                actions = [ofp_parser.OFPActionOutput(ofp.OFPP_FLOOD)]
            self.add_flow(datapath, in_port, dst, self.PROBE_ETH_TYPE, actions)
                        
            if src in self.probe_send_times:
                send_time = self.probe_send_times.pop(src)
                if send_time:
                    latency1 = (now - send_time) * 1000
                    self.t_latency = latency1
                    self.t_timestamp = timestamp
                    # self.logger.info("Latency s1-s2: %.3f ms", latency1)
            
            if src in self.probe_send_times2:       
                send_time = self.probe_send_times2.pop(src)
                if send_time:
                    latency2 = (now - send_time) * 1000
                    self.t_latency2 = latency2
                    self.t_timestamp = timestamp
                    # self.logger.info("Latency s2-s3: %.3f ms\n", latency2)

    # Hàm thêm flow rule
    def add_flow(self, datapath, in_port, dst, dl_type, actions):
        ofp = datapath.ofproto
        ofp_parser = datapath.ofproto_parser

        match = ofp_parser.OFPMatch(in_port = in_port, dl_dst=haddr_to_bin(dst), dl_type = dl_type)

        mod = ofp_parser.OFPFlowMod(
            datapath=datapath, match=match, cookie=0,
            command=ofp.OFPFC_ADD, idle_timeout=0, hard_timeout=0,
            priority=60000,
            flags=ofp.OFPFF_SEND_FLOW_REM, actions=actions)
        datapath.send_msg(mod)
      
