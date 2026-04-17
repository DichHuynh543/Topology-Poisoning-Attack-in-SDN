#!/usr/bin/env python3

import subprocess
import time

# Controller IP and port
controller_ip = '127.0.0.1'
controller_port = 6633
controller_target = f'tcp:{controller_ip}:{controller_port}'

# Mininet

#s1-eth1<->h1-eth0 
#s2-eth1<->h2-eth0 
#s3-eth1<->h3-eth0
 
#s1-eth2<->s2-eth2 
#s2-eth3<->s3-eth2 

bridge_1 = 's1'
bridge_2 = 's2'
bridge_3 = 's3'
ethernet_1 = 'eth1'
ethernet_2 = 'eth2'
ethernet_3 = 'eth3'

# Fake
bridge_fake = 's4'
datapath_id = '0000000000000004'
bridge_fake_2 = 's5'
datapath_id_2 = '0000000000000005'

# s6 là switch đầu tiên trong chuỗi giữa s4 và s5
start_idx = 6 
hop_count = 1
chain_bridges = [f's{i}' for i in range(start_idx, start_idx + hop_count)]
chain_path = ['s4'] + chain_bridges + ['s5']

def run_cmd(cmd, check=True):
    subprocess.run(cmd, check=check)
    
def delete_link(bridge1, eth1, bridge2, eth2):
    run_cmd(['sudo', 'ip', 'link', 'delete', f'{bridge1}-{eth1}'])
    run_cmd(['sudo', 'ovs-vsctl', 'del-port', bridge1, f'{bridge1}-{eth1}'])
    run_cmd(['sudo', 'ovs-vsctl', 'del-port', bridge2, f'{bridge2}-{eth2}'])
    print(f"Delete link {bridge1}-{eth1} <-> {bridge2}-{eth2}.\n")
    time.sleep(0.5)
    
def create_ovs_bridge(name, dpid):
    run_cmd(['sudo', 'ovs-vsctl', 'add-br', name])
    run_cmd(['sudo', 'ovs-vsctl', 'set', 'bridge', name, f'other-config:datapath-id={dpid}'])
    run_cmd(['sudo', 'ovs-vsctl', 'set-controller', name, controller_target])
    print(f"Created bridge '{name}' with DPID {dpid}.")
    add_flows(name)

def add_flows(bridge):
    lldp_flow = f"priority=65535,dl_type=0x88cc,dl_dst=01:80:c2:00:00:0e,actions=drop"
    ipv6_flow = f"priority=65535,dl_type=0x86dd,actions=drop"
    
    run_cmd(['sudo', 'ovs-ofctl', 'add-flow', bridge, lldp_flow])
    run_cmd(['sudo', 'ovs-ofctl', 'add-flow', bridge, ipv6_flow])
    # print(f"Added drop flows to {bridge}")

def connect_switches(sw1, eth1, sw2, eth2, ofport_request=None):
    run_cmd(['sudo', 'ip', 'link', 'add', f'{sw1}-{eth1}', 'type', 'veth', 'peer', 'name', f'{sw2}-{eth2}'])
    run_cmd(['sudo', 'ovs-vsctl', 'add-port', sw1, f'{sw1}-{eth1}'])
    run_cmd(['sudo', 'ovs-vsctl', 'add-port', sw2, f'{sw2}-{eth2}'])
    if ofport_request is not None:
        run_cmd(['sudo', 'ovs-vsctl', 'set', 'Interface', f'{sw2}-{eth2}', f'ofport_request={ofport_request}'])
    run_cmd(['sudo', 'ip', 'link', 'set', f'{sw1}-{eth1}', 'up'])
    run_cmd(['sudo', 'ip', 'link', 'set', f'{sw2}-{eth2}', 'up'])
    print(f"\nConnected {sw1}-{eth1} <-> {sw2}-{eth2}.")

def setup_chain_switches():
    for i, bridge in enumerate(chain_bridges):
        run_cmd(['sudo', 'ovs-vsctl', '--if-exists', 'del-br', bridge], check=False)
        dpid = f"{start_idx + i:016x}"
        create_ovs_bridge(bridge, dpid)

    for i in range(len(chain_path) - 1):
        br1 = chain_path[i]
        br2 = chain_path[i + 1]
        run_cmd(['sudo', 'ip', 'link', 'delete', f'{br1}-{br2}'], check=False)
        # run_cmd(['sudo', 'ip', 'link', 'delete', f'{br2}-{br1}'], check=False)
        connect_switches(br1, br2, br2, br1)

def main():
    try:
        # Delete link s1-s2 in mininet
        delete_link(bridge_1, ethernet_2, bridge_2, ethernet_2)

        # Switch s4, s5
        create_ovs_bridge(bridge_fake, datapath_id)
        create_ovs_bridge(bridge_fake_2, datapath_id_2)
        
        # Connect to switch in mininet 
        # s4-eth1 <-> s1-eth2; s5-eth2 <-> s2-eth2
        connect_switches(bridge_fake, ethernet_1, bridge_1, ethernet_2, ofport_request=2)
        connect_switches(bridge_fake_2, ethernet_2, bridge_2, ethernet_2, ofport_request=2)

        # s4 - chain_switch - s5
        setup_chain_switches()

    except subprocess.CalledProcessError as e:
        print("\n!!! Subprocess error !!!")
        print(f"Command failed: {e.cmd}")

if __name__ == '__main__':
    main()
    
