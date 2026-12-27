package formation_jitter;

import inet.environment.common.PhysicalEnvironment;
import inet.networklayer.configurator.ipv4.Ipv4NetworkConfigurator;
import inet.node.ethernet.Eth100M;
import inet.node.inet.StandardHost;
import inet.node.inet.WirelessHost;
import inet.node.wireless.AccessPoint;
import inet.physicallayer.wireless.ieee80211.packetlevel.Ieee80211ScalarRadioMedium;
import inet.visualizer.canvas.integrated.IntegratedCanvasVisualizer;

// Red inalámbrica IEEE 802.11b DCF en topología estrella centralizada en a0 (AP/Líder)
// Recrea la Figura 8 y Tabla 1 de Anzola et al. (RIAI 2024).
network FormationNet
{
    parameters:
        int numBg = default(0); // Fuentes de tráfico background (f0=0 .. f9=9)
        @display("bgb=60,60");

    submodules:
        visualizer: IntegratedCanvasVisualizer {
            @display("p=5,5");
        }
        configurator: Ipv4NetworkConfigurator {
            @display("p=5,12");
        }
        radioMedium: Ieee80211ScalarRadioMedium {
            @display("p=5,20");
        }
        physicalEnvironment: PhysicalEnvironment {
            @display("p=5,28");
        }

        // Agente líder / Punto de Acceso (a0)
        a0: AccessPoint {
            @display("p=20,30;i=device/accesspoint");
        }

        // Generador de tráfico de control del líder (co-localizado en a0)
        leaderCtrl: StandardHost {
            @display("p=18,30;i=abstract/person");
        }

        // Nodo sumidero de tráfico externo (ns)
        ns: StandardHost {
            @display("p=22,30;i=device/server");
        }

        // 3 Agentes seguidores (a1, a2, a3) - Pioneer 3-DX
        a1: WirelessHost {
            @display("p=21,30;i=misc/node_vs");
        }
        a2: WirelessHost {
            @display("p=19.5,30.86;i=misc/node_vs");
        }
        a3: WirelessHost {
            @display("p=19.5,29.14;i=misc/node_vs");
        }

        // Fuentes de tráfico externo / background (f1..f9)
        bg[numBg]: WirelessHost {
            @display("i=device/laptop");
        }

    connections allowunconnected:
        leaderCtrl.ethg++ <--> Eth100M <--> a0.ethg++;
        ns.ethg++ <--> Eth100M <--> a0.ethg++;
}
