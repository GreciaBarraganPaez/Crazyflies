# Inicio rápido de la simulación

## Arranque normal

Desde la raíz del proyecto, haz doble clic en:

```text
Start-SwarmGesture.cmd
```

El launcher selecciona automáticamente la distribución WSL con ROS 2 Jazzy y
abre cuatro ventanas:

1. ROS 2 + RViz.
2. Controlador de gestos.
3. Marcadores coloreados.
4. Webcam de Windows.

Cuando aparezca `Listening on UDP` en la ventana del hub, haz clic en la
ventana de la webcam y pulsa `E` para activar el envío de gestos.

## Menú inicial del hub

Después de activar la webcam, selecciona el modo con la mano:

| Señal | Modo |
| --- | --- |
| Un dedo | Formaciones, 19 drones |
| Paz / dos dedos | Snake jugable, 8 drones |
| Tres dedos | Seguimiento de mano, 1 dron |

Para armar el modo seleccionado, mantén dos dedos índices durante un segundo.
Después muestra un dedo para despegar la simulación.

## Figuras de la formación de 19 drones

En el modo Formaciones están disponibles:

| Señal | Figura o acción |
| --- | --- |
| Paz | Corazón pulsante |
| Tres dedos | Onda seno viajera |
| OK | Espiral rotatoria |
| Dos signos de paz | Luna llena/media luna |
| Dos signos OK | Hélice 3D móvil |
| Puño | Regreso a la cuadrícula |
| Palma abierta | Regreso a cuadrícula y aterrizaje |

También se pueden escribir `heart`, `sine`, `spiral`, `moon`, `helix`, `demo` o
`status` en la ventana del bridge.

El dron virtual `cf231` está resaltado en rojo y etiquetado. Es el dron que se
usa como referencia para la integración con el Crazyflie físico.

## Snake

Para el Snake automático, usa:

```text
Tools\Launch\Start-SwarmGesture-Snake.cmd
```

Para el Snake controlado con la mano, usa:

```text
Tools\Launch\Start-SwarmGesture-Snake-Player.cmd
```

No ejecutes dos modos simultáneamente.

## Simulación física opcional

El arranque normal usa el preview ideal. Para la alternativa física de ROS,
usa `SwarmGesture-Tools.cmd` y selecciona la opción de physics. Es más lenta y
no representa todavía un vuelo real seguro.

## Integración con el Crazyflie físico

Para iniciar la simulación junto con el puente físico, usa este lanzador.

```text
Start-Hardware-SwarmGesture.cmd
```

Espera `Estado de cf231 recibido desde WSL` en la ventana
**SwarmGesture - Crazyflie fisico**. Con Formaciones armadas, un índice solicita
el despegue de los drones virtuales y del Crazyflie físico si su supervisor lo
permite. Para terminar, muestra la palma abierta o usa `Land-Hardware.cmd`.
Consulta [el flujo del puente y los registros](../Hardware_Implementation/ROS_HARDWARE_BRIDGE.md).
