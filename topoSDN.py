#!/usr/bin/env python

from mininet.topo import Topo

#s1-eth1<->h1-eth0 
#s2-eth1<->h2-eth0 
#s3-eth1<->h3-eth0
 
#s1-eth2<->s2-eth2 
#s2-eth3<->s3-eth2 

class mytopo(Topo):
    def build(self):
        # Add switches
        s1 = self.addSwitch('s1')
        s2 = self.addSwitch('s2')
        s3 = self.addSwitch('s3')

        # Add hosts with IPs
        h1 = self.addHost('h1', ip='10.0.0.1/8')
        h2 = self.addHost('h2', ip='10.0.0.2/8')
        h3 = self.addHost('h3', ip='10.0.0.3/8')

        # Add links host-switch
        self.addLink(s1, h1)
        self.addLink(s2, h2)
        self.addLink(s3, h3)

        # Add links switch-switch
        self.addLink(s1, s2)
        self.addLink(s2, s3)

topos = {'mytopo': (lambda: mytopo())}

