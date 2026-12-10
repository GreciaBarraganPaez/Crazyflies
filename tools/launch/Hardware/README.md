# Hardware launchers

Estos accesos directos se ejecutan con doble clic desde Windows. Todos parten
de la raíz del proyecto y mantienen la ventana abierta para poder ver los
mensajes de conexión.

## Inicio completo

Haz doble clic en `Start-Hardware-SwarmGesture.cmd`. Primero comprueba la
telemetría del Crazyflie. Si pasa, abre el hub de ROS con RViz y webcam, y una
ventana **SwarmGesture - Crazyflie fisico**. Esta ventana aloja el enlace a WSL
y el puente Crazyradio.

1. `Test-Hardware-Connection.cmd` comprueba la telemetría del supervisor sin
   enviar órdenes al dron.
2. `Start-Hardware-Bridge.cmd` conecta el Crazyflie a un hub de ROS ya iniciado.
3. `Start-Hardware-Telemetry.cmd` envía batería y actitud al receptor ROS.
   Ejecútalo con el puente Crazyradio cerrado.
4. `Land-Hardware.cmd` y `Emergency-Stop-Hardware.cmd` envían órdenes locales
   al puente. Usa Ctrl+C en su ventana para un cierre normal.

La URI se configura en `$Uri` de `Start-Hardware.ps1`. La referencia virtual es
`cf231`. El gesto de despegue en la simulación activa el seguimiento físico.
Consulta [el flujo y los logs](../../../Hardware_Implementation/ROS_HARDWARE_BRIDGE.md).
