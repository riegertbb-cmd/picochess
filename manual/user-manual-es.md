# Manual de usuario del cliente web de PicoChess

Primer borrador, español

Traducido con Claude (IA de Anthropic), GPL-3.0-or-later; todavía no lo ha leído ningún hablante nativo.

Este manual describe el cliente web moderno de PicoChess y las opciones de sus
menús. Es la traducción del manual en inglés.

## 1. Qué hace PicoChess

PicoChess te permite jugar al ajedrez contra un motor de ajedrez, analizar
posiciones, reproducir partidas, usar un tablero de ajedrez electrónico físico y
controlar la partida desde un navegador web.

Una característica distintiva de PicoChess es su amplia variedad de motores. El
menú Moderno contiene motores actuales, mientras que el menú Retro incluye
motores de ordenadores de ajedrez clásicos, entre ellos emulaciones basadas en
MAME. Así puedes jugar y analizar con muchas personalidades de motor y estilos
de juego históricos diferentes.

También puedes ampliar la lista de motores con tus propios motores modernos o
retro añadiendo el ejecutable de un motor y su configuración. Consulta la sección
**How to add more engines?** del README para ver los detalles de instalación.

El cliente web es útil en una pantalla táctil de Raspberry Pi, una tableta, un
teléfono o un ordenador de la misma red. Algunas funciones son principalmente
para tableros electrónicos físicos y otras son principalmente para el uso solo
desde la web. Las descripciones de los menús que aparecen más abajo mencionan
estas diferencias cuando son importantes.

## 2. Las partes principales del cliente web

### Tablero de ajedrez

El tablero de ajedrez muestra la posición actual de la partida. En el modo solo
web puedes mover las piezas en el tablero web. Cuando hay un tablero electrónico
físico conectado, las jugadas reales normalmente proceden de él, y el tablero web
refleja la partida.

### Zona del reloj

La zona del reloj muestra el tiempo, los mensajes del motor, los mensajes de
análisis y mensajes breves de estado. Durante una partida normalmente muestra el
tiempo restante de ambos jugadores. En algunos modos de análisis puede mostrar en
su lugar la mejor jugada, la evaluación o la profundidad del motor.

### Controles rápidos

Los controles rápidos junto al reloj dan acceso rápido a acciones habituales,
como pausar o reanudar, pedir una pista, ver la evaluación y cambiar de bando. El
control de pausa/reproducción depende del contexto:

- mientras corre tu tiempo, pausa el reloj;
- cuando está en pausa, reanuda la partida;
- mientras el motor está pensando, le pide que mueva ya;
- cuando una jugada del motor está pendiente en el tablero, puede pedir una
  jugada alternativa;
- durante la reproducción de un PGN, pausa o reanuda la reproducción.

### Lista de jugadas PGN

La lista de jugadas PGN muestra el historial de jugadas. Al hacer clic en una
jugada de la lista, se selecciona esa posición en el tablero web. Esto es útil
para repasar, analizar y usar la función Posición > Fijar posición.

### Zona de análisis

La zona de análisis puede mostrar el análisis del backend de PicoChess y, si está
activado, el análisis de Stockfish en el navegador. El análisis del backend
procede de PicoChess o de PicoTutor. El análisis del navegador se ejecuta en el
navegador web y puede consumir CPU adicional en el aparato que muestra la página
web.

### Pestañas de libro de aperturas y partidas

La zona de pestañas antigua sigue conteniendo información útil, como las jugadas
del libro de aperturas, las líneas de análisis, la información del vigilante y
las herramientas de búsqueda de partidas o PGN.

### Menú principal

Abre el menú principal con el botón de menú del cliente web. El menú moderno está
organizado en mosaicos:

- Modo
- Motor
- Tiempo
- Libro del motor
- Tutor
- Posición
- Partida
- Sistema
- Pantalla

Cada mosaico abre un grupo de ajustes o acciones relacionados.

## 3. Empezar una partida normal

### Con un tablero electrónico físico

1. Conecta y enciende el tablero electrónico.
2. Coloca las piezas en la posición inicial normal.
3. Elige el motor, el control de tiempo y el modo de juego si quieres
   cambiarlos.
4. Empieza haciendo una jugada en el tablero físico, o usa los controles del
   reloj o de la web para que PicoChess mueva primero.

Si el tablero se devuelve físicamente a la posición inicial normal, PicoChess lo
considera una nueva partida.

### Sin un tablero electrónico físico

1. Si es necesario, ajusta el tipo de tablero electrónico a Ninguno.
2. Usa el tablero web para hacer las jugadas.
3. Elige los ajustes de modo, motor y tiempo desde el menú web.

### Elegir quién mueve primero

En el modo Jugar, si es tu turno, haz una jugada. Si quieres que el motor mueva
primero, usa Cambiar bandos o el control de pausa/reproducción, según el estado
actual de la partida.

## 4. Consejos básicos para jugar

- Espera a que PicoChess termine sus mensajes antes de hacer la siguiente jugada
  física.
- Si se muestra una jugada del motor, haz esa jugada en el tablero electrónico,
  a menos que pidas una jugada alternativa.
- Si el tablero web y el tablero físico dejan de estar sincronizados, usa el
  menú Posición para volver a sincronizarlos.
- En un tablero electrónico físico, lo que cuenta es la colocación real de las
  piezas. El tablero web es una superficie de visualización y control, no la
  referencia de lo que hay físicamente.

## 5. Menú Modo

El menú Modo decide qué hace PicoChess con la posición actual.

### Seleccionar modos en un tablero electrónico físico

En un tablero electrónico físico puedes seleccionar estos modos desde la posición
inicial normal colocando una dama blanca adicional en la quinta fila. PicoChess
confirma el modo seleccionado; después, devuelve el tablero a la posición inicial
normal.

Coloca la dama blanca adicional en:

- **a5** para Jugar
- **b5** para Reproducir PGN
- **c5** para Introducir jugadas · Pistas
- **d5** para Introducir jugadas · Eval.
- **e5** para Partida para dos
- **f5** para Análisis
- **g5** para Práctica
- **h5** para Dos jugadores remotos

Mano y Cerebro se selecciona desde el menú Modo de la web y no tiene un atajo con
la dama adicional.

### Jugar

Jugar es el modo habitual para jugar contra el motor. Tú juegas con un bando y el
motor juega con el otro. El reloj y la secuencia de jugadas funcionan como en una
partida normal.

Úsalo cuando quieras una partida estándar contra el motor seleccionado.

### Práctica

Práctica es un modo de juego pensado para la práctica guiada. Sigue siendo un
modo de usuario contra motor, pero PicoChess puede aplicar un comportamiento de
entrenamiento según el motor seleccionado y los ajustes del tutor.

Úsalo cuando quieras practicar en lugar de limitarte a jugar una partida como si
fuera puntuable.

### Introducir jugadas · Pistas

Introducir jugadas · Pistas te permite introducir jugadas de ambos bandos
mientras PicoChess muestra jugadas sugeridas. El motor no juega automáticamente
como tu rival, y las jugadas se anotan en la planilla de la partida.

Úsalo cuando quieras ayuda para encontrar jugadas mientras sigues controlando
ambos bandos.

### Introducir jugadas · Eval.

Introducir jugadas · Eval. te permite introducir jugadas de ambos bandos mientras
PicoChess muestra la evaluación y la profundidad de búsqueda del motor. La
evaluación se muestra normalmente desde el punto de vista de las blancas: un
valor positivo favorece a las blancas y un valor negativo favorece a las negras.
Las jugadas se anotan en la planilla de la partida.

Úsalo cuando quieras saber sobre todo quién está mejor y por cuánto.

### Análisis

Análisis es el análisis libre con el motor principal seleccionado. PicoChess
analiza la posición actual sin hacer jugadas por ninguno de los bandos.

Úsalo para estudiar una posición, comprobar una posición de un PGN o analizar
ambos bandos sin empezar una partida normal.

#### Exploración temporal durante una partida

Hay dos formas de investigar una posición sin incorporar las jugadas de prueba a
la partida actual.

**Explorar** es la opción exclusiva del cliente web. En la zona de análisis, pon
**Explorar** en **Sí** y después haz jugadas de prueba legales en el tablero web.
El estado del tablero empieza por `Explore:` mientras esta variante temporal está
activa. El tablero físico, la partida del backend y el PGN guardado no cambian.
Vuelve a poner **Explorar** en **No** para que el tablero web regrese a la
posición actual de la partida.

Usa **Modo > Análisis** cuando quieras que el propio PicoChess analice una
posición temporal, sobre todo si usas un tablero electrónico físico. Al entrar en
Análisis se guarda un punto de control de la partida actual. Puedes mover piezas,
introducir jugadas, cambiar el turno o configurar una posición para analizarla
sin sustituir esa partida guardada.

Para volver, abre el menú Modo y usa su comando contextual **Volver a**.
PicoChess restaura primero la partida guardada. Con un tablero electrónico
físico, vuelve a colocar las piezas en la posición restaurada y espera la
confirmación de la posición antes de que la partida continúe en el modo anterior.
Sin un tablero electrónico físico, el regreso es inmediato.

Si eliges otro modo en lugar del comando de volver, la posición actual de
Análisis se acepta como la nueva posición de la partida.

### Reproducir PGN

Reproducir PGN sirve para recorrer paso a paso o reproducir una partida PGN
cargada. Es independiente de jugar una nueva partida contra un motor.

Úsalo cuando quieras repasar una partida existente jugada a jugada.

### Mano y Cerebro

Mano y Cerebro permite elegir entre los modos de entrenador Cerebro y Mano.

- Cerebro: PicoChess te ayuda automáticamente sobre el tipo de jugada o idea que
  debes buscar.
- Mano: PicoChess te permite levantar una pieza para preguntar si esa pieza
  forma parte de una buena jugada.

Estos modos están vinculados al comportamiento de entrenador de PicoTutor y son
útiles sobre todo para entrenar.

### Partida para dos

Partida para dos permite que dos personas jueguen en el tablero físico mientras
PicoChess observa sin jugar por ninguno de los bandos. El reloj se puede seguir
usando y el motor puede pensar en silencio en segundo plano.

Úsalo para partidas entre personas en las que PicoChess deba observar.

### Dos jugadores remotos

Dos jugadores remotos es para una partida en la que un jugador usa el cliente web
y el otro usa el tablero físico.

Úsalo solo cuando tengas intención de jugar con un jugador web remoto.

## 6. Menú Motor

El menú Motor selecciona el motor de ajedrez y, si está disponible, su nivel.

### Moderno

Los motores modernos son motores actuales pensados para el juego y el análisis
normales.

### Retro

Los motores retro emulan ordenadores de ajedrez antiguos o estilos de juego
antiguos. Algunos motores retro tienen ajustes especiales de velocidad, sonido,
pantalla e imágenes en el menú Sistema.

### Especial

Especial contiene los motores marcados como preferidos en la configuración de
motores de PicoChess.

### Niveles del motor

Después de seleccionar un motor, PicoChess puede mostrar una lista de niveles.
Pueden ser niveles ELO, niveles de habilidad, personalidades u otras opciones
propias de cada motor.

Cambiar de motor o de nivel afecta a las futuras jugadas y análisis del motor. No
cambia las jugadas ya realizadas.

## 7. Menú Tiempo

El menú Tiempo controla cuánto tiempo usan el motor y los jugadores.

### Blitz: minutos por partida

Cada bando recibe un número fijo de minutos para toda la partida.

Úsalo para partidas normales con reloj, por ejemplo de 5 o 15 minutos.

### Fischer: partida con incremento

Cada bando recibe un tiempo inicial más un incremento que se añade después de
cada jugada.

Por ejemplo, 5+3 significa 5 minutos para la partida y 3 segundos añadidos
después de cada jugada.

### Torneo

Los controles de torneo usan un formato más estructurado, con un número de
jugadas, un tiempo principal e incrementos o periodos secundarios.

Úsalo para partidas más largas que deban parecerse a los controles de tiempo de
torneo.

### Tiempo fijo: segundos por jugada

El motor recibe un número fijo de segundos para cada jugada.

Úsalo cuando quieras que el motor tarde un tiempo previsible en responder, en
lugar de tener un reloj para toda la partida.

### Profundidad

El motor busca hasta una profundidad fija medida en medias jugadas. Una media
jugada es la jugada de un solo bando.

Úsalo para pruebas o análisis en los que quieras que el motor se detenga en una
profundidad de búsqueda conocida.

### Nodos

El motor examina un número fijo de nodos. Un nodo es una posición examinada en el
árbol de búsqueda del motor.

Úsalo principalmente para pruebas, comparaciones o configuraciones especiales del
motor.

## 8. Menú Libro del motor

El menú Libro del motor selecciona el libro de aperturas que usa el motor con el
que juegas.

Un libro de aperturas puede hacer que el motor juegue al instante jugadas de
apertura conocidas en lugar de calcular desde la primera jugada. Si eliges No o
Sin libro, el motor calcula desde el principio.

Este ajuste es para el libro del motor con el que juegas. Es independiente de
cualquier pestaña web que solo muestre información de aperturas al usuario.

La pestaña **Libros** solo cambia las jugadas y estadísticas del libro de
aperturas que se muestran en el cliente web. Seleccionar un libro ahí **no**
cambia el libro de aperturas que usa el motor. Para cambiar el libro del motor,
usa **Menú > Libro del motor**.

## 9. Menú Tutor

El menú Tutor controla las funciones de PicoTutor. PicoTutor puede observar
partidas, evaluar jugadas, dar pistas y generar comentarios.

### Vigilante

Vigilante activa o desactiva la observación de PicoTutor. Cuando está activado,
PicoTutor sigue la partida y puede avisar de errores o dar información útil.

Úsalo si quieres recibir valoraciones mientras juegas o repasas.

### Entrenador

Entrenador controla hasta qué punto ayuda activamente PicoTutor.

- No: sin ayuda del entrenador.
- Sí: comentarios normales del entrenador.
- Levantar: pide ayuda levantando una pieza.
- Cerebro: pistas automáticas al estilo del modo Cerebro.
- Mano: pregunta si una pieza levantada es una buena candidata.

Los ajustes del entrenador pueden afectar al desarrollo del juego porque cambian
cuándo y cómo aparecen las pistas o las indicaciones de entrenamiento.

### Explorador

Explorador activa la información de exploración de aperturas o posiciones cuando
está disponible.

Úsalo para obtener orientación adicional sobre posiciones conocidas o elecciones
de apertura.

### Comentario

Comentario controla si PicoTutor guarda comentarios para el PGN.

- No: sin comentarios del tutor.
- Motor: comenta las evaluaciones relevantes del motor.
- Todos: incluye comentarios más amplios del tutor.

Estos comentarios pueden aparecer más tarde en los archivos PGN guardados.

### Probabilidad

Probabilidad controla con qué frecuencia se dan algunos comentarios o
indicaciones del tutor. Un valor más alto significa que es más probable que
PicoTutor comente.

### Pista

Pista pide a PicoChess una pista en la posición actual.

## 10. Menú Posición

El menú Posición se usa para mantener sincronizados PicoChess, el tablero web y
un tablero electrónico físico.

### Turno

Establece si les toca mover a las blancas o a las negras al escanear una posición
física.

Esto importa porque la misma colocación de piezas puede ser una posición legal
distinta según a quién le toque mover.

### Lado del tablero

Establece si el tablero físico se usa con las blancas en el lado inferior normal
o con las negras abajo.

Úsalo si has girado el tablero físico.

### Chess960

Activa la interpretación del enroque de Chess960 para la configuración de
posiciones.

Úsalo solo para posiciones de Chess960/Fischer Random y asegúrate de que el motor
seleccionado sea compatible con Chess960.

### Enroque

Establece los derechos de enroque de la posición escaneada:

- Blancas O-O
- Blancas O-O-O
- Negras O-O
- Negras O-O-O

Los derechos de enroque no se pueden deducir solo de la colocación de las piezas,
así que PicoChess necesita esta información al configurar una posición
personalizada.

### Escanear: Leer tablero electrónico

Escanear lee la posición actual del tablero electrónico físico y hace que
PicoChess use esa posición. Es útil cuando las piezas del tablero electrónico
forman la posición desde la que quieres empezar.

Uso habitual:

1. Pon las piezas en el tablero electrónico.
2. Establece el turno, el lado del tablero, Chess960 y los derechos de enroque.
3. Elige Escanear.
4. PicoChess empieza desde la posición escaneada del tablero electrónico.

### Fijar posición: Fijar en tablero electrónico

Fijar posición envía a PicoChess la posición web/PGN seleccionada en ese momento.
Si hay un tablero electrónico físico conectado, después colocas las piezas en él
para que coincidan con esa posición.

Uso habitual:

1. Haz clic en una jugada de la lista de jugadas PGN para seleccionar la
   posición posterior a esa jugada.
2. Abre Posición.
3. Elige Fijar posición.
4. PicoChess olvida las jugadas posteriores del PGN y conserva el historial de
   la partida hasta el punto seleccionado.
5. Coloca las piezas del tablero electrónico para que coincidan con la posición
   seleccionada.
6. Sigue jugando o elige un modo de análisis.

El resultado que se busca es que el cliente web, el estado de la partida en el
backend y el tablero electrónico físico coincidan en la misma posición y el mismo
historial de jugadas.

## 11. Menú Partida

El menú Partida contiene acciones directas sobre la partida.

### Nueva partida

Empieza una nueva partida. Esto borra el estado de la partida actual y vuelve a
una partida desde cero.

### Pista

Pide a PicoChess una pista en la posición actual.

### Deshacer jugada

Deshace la jugada anterior. Si lo repites, puedes retroceder a lo largo de la
partida.

En un tablero electrónico físico, mantén las piezas sincronizadas con la posición
a la que has retrocedido.

### Guardar

Guarda la partida actual en una ranura.

### Cargar

Carga una partida guardada en una ranura, o carga la última partida.

### Finalizar partida

Establece manualmente el resultado de la partida:

- Ganan las blancas
- Ganan las negras
- Tablas

Úsalo cuando se conoce el resultado pero no se ha detectado automáticamente.

### Jugada alternativa

Pide una jugada alternativa del motor cuando hay una jugada del motor disponible
o pendiente.

Úsalo si no quieres hacer la primera sugerencia del motor.

### Continuar última

Continúa desde la última partida o la última posición almacenada, cuando es
compatible.

### Cambiar bandos

Cambia el bando con el que juega el usuario. La orientación del tablero en el
cliente web también puede invertirse.

### Rendirse

Abandona la partida actual. Solo está disponible cuando hay una partida activa.

### Mover ahora

Detiene la búsqueda del motor y le pide que juegue inmediatamente. Solo está
disponible cuando el motor está pensando.

### Jugador

Establece el nombre y el ELO del jugador. Esta información se puede usar en las
cabeceras PGN.

### Descargar PGN

Descarga la partida actual como archivo PGN desde el navegador.

### Subir PGN

Abre la página de subida de PGN para poder cargar un PGN en PicoChess.

## 12. Menú Sistema

El menú Sistema contiene los ajustes de aparato, sonido, idioma, voz, retro y
mantenimiento.

### Alimentación

Contiene acciones del sistema:

- Apagar
- Reiniciar
- Salir de PicoChess
- Actualizar PicoChess

Úsalas con cuidado. Apagar y reiniciar afectan a la Raspberry Pi o al sistema
anfitrión.

### Información

Muestra información del sistema, como la versión de PicoChess, el estado de git,
las direcciones IP, la ubicación y la información de la batería cuando está
disponible.

### Picochess.ini

Abre la página de ajustes para editar la configuración de PicoChess.

### Sonido en este dispositivo

Solo los teléfonos y ordenadores de la red tienen esta tecla. Hace lo mismo que
la tecla «Sonido» de la página de la partida: mientras está activada, este
dispositivo habla con la voz elegida en Voz del ordenador y Voz del jugador. Si
allí no hay ninguna, el navegador habla con una voz propia en el idioma elegido.
El navegador recuerda el ajuste; al volver a abrir la página, a menudo solo habla
después del primer toque. Mientras no hayas usado la tecla, el sonido se activa
solo cuando juegas contra el motor en la pantalla de este dispositivo.

### Voz solo en móvil/PC

Desactivado: el ordenador de ajedrez habla y los dispositivos con el
sonido activado hablan también. Solo calla mientras el sonido del dispositivo en
el que juegas se ha activado solo y la página está a la vista. Activado: mientras haya conectado al menos un
dispositivo con el sonido activado, el altavoz del ordenador de ajedrez calla.

### Sistema de audio

Selecciona el sistema de audio local:

- Nativo: pensado para sistemas Wayland/PipeWire.
- SoX: vía de reproducción para X11 antiguo o sistemas heredados.

Es un ajuste técnico y puede requerir reiniciar PicoChess.

### Señales sonoras

PicoChess puede emitir pitidos o tonos con las jugadas, las confirmaciones y una posición equivocada. No, Algunos
pitidos y Todos los pitidos se refieren al reloj DGT. Los cuatro sonidos salen por el altavoz, sustituyen a los pitidos y
valen enseguida:

- No
- Algunos pitidos
- Todos los pitidos
- Madera
- Marimba
- Campanas
- Tonos sencillos

### Idioma

Establece el idioma de PicoChess. Las opciones actuales del menú incluyen inglés,
alemán, neerlandés, francés, español e italiano.

### Voz del ordenador

Selecciona el locutor de la voz del ordenador/motor para el anuncio hablado de
las jugadas y la salida de PicoTalker. Silenciar desactiva esa voz.
Las voces `clara` y `kristin` (inglés) y `thorsten` (alemán) forman parte de PicoChess y
tienen todos los anuncios. Si la voz elegida ya no existe, la sustituye una de
ellas u otra voz del idioma. Una estrella marca las voces que has añadido tú;
eres responsable de tener derecho a usarlas. Véase `docs/voices.md`.

### Voz del jugador

Selecciona el locutor de la voz del usuario. Silenciar desactiva esa voz.

### Anuncios

Las preferencias para las jugadas habladas. Cada elección vale enseguida y queda
guardada.

- **Jugadas anunciadas**: ninguna jugada, solo las del rival (de fábrica) o ambos
  bandos. El jaque, el mate, el rey ahogado, las tablas y su oferta, el final de la
  partida, el tiempo agotado y las jugadas ilegales se anuncian siempre. Con
  «ninguna jugada» PicoChess tampoco hace comentarios. Las indicaciones no cambian.
  Cuando se mueven ambos bandos en un tablero, ninguna jugada es de un rival: solo
  se anuncian todas con «ambos bandos». Al reproducir una partida se anuncian todas
  las jugadas, salvo con «ninguna jugada». A dos jugadores con el reloj de ajedrez
  de la pantalla no se les molesta.
- **Decir «peón»**: de fábrica «peón, E cuatro»; si no, solo «E cuatro».
- **Anunciar las capturas**: completo («dama captura la torre en F tres») o
  breve («dama captura torre, F tres»). Si pueden capturar dos peones, se dice
  también la columna.
- **Decir la casilla de salida**: desactivado de fábrica. Activado, cada anuncio
  nombra la casilla de la que viene la pieza («caballo de G uno a F tres»). Si
  dos piezas iguales pueden ir a una casilla, se dice siempre.
- **Nombre de los enroques**: corto y largo, o pequeño y grande.
- **Pronunciación del enroque**: cómo se dice la palabra alemana.

Los cinco últimos mosaicos aparecen solo si la voz elegida tiene las
grabaciones: todos con «thorsten» (alemán), todos menos el último con «clara» y
«kristin» (inglés). Tras tocar oyes un ejemplo. Si
no hay ninguna voz elegida y habla el navegador, aparecen todos menos el último.

Si la voz del jugador está silenciada, no se dice nada tras tus jugadas. Cuando
nadie dice un anuncio necesario, por ejemplo porque la voz está silenciada o el
volumen está a cero, aparece un momento en letras grandes en la página. Un teléfono
o un PC lo muestra cuando su propio sonido está apagado.

### Velocidad de voz

Cambia la velocidad de reproducción de la voz. Los valores más bajos son más
lentos y los valores más altos son más rápidos.

### Volumen

Cambia el volumen de la voz.

### Velocidad retro

Controla la velocidad de reproducción de los motores retro. Afecta a los motores
de estilo retro/MAME y puede ir desde porcentajes de velocidad bajos hasta la
velocidad máxima.

### Sonido retro

Activa o desactiva el sonido de los motores retro cuando es compatible.

### Pantalla retro

Activa o desactiva la pantalla o las imágenes de los motores retro cuando es
compatible.

### Ventana retro

Elige si las imágenes retro se abren en una ventana o en pantalla completa cuando
es compatible.

### Vista retro

Muestra la siguiente vista de la ilustración del motor retro. Toca otra vez para ver la
siguiente. En un tablero electrónico, levanta los dos reyes y vuelve a colocarlos para lograr
lo mismo. La vista se conserva para el próximo inicio de ese motor.

### Información retro

Muestra las funciones que tiene activadas el motor retro actual.

### Preferencias

Contiene preferencias de pantalla y notación:

- Lado del reloj: elige si el reloj se muestra a la izquierda o a la derecha.
- Notación: elige la notación de jugadas corta o larga.
- Confirmar: activa o desactiva los mensajes de confirmación.
- Mayúsculas: muestra el texto del reloj en mayúsculas o de forma normal.
- Nombre del motor: muestra u oculta el nombre del motor.

### Tablero electrónico

Selecciona el tipo de tablero físico:

- DGT
- Certabo
- ChessLink
- ChessNut
- iChessOne
- Ninguno

Elige Ninguno para usarlo solo desde la web.

### WiFi/BT

Contiene acciones auxiliares de red y Bluetooth:

- Alternar punto de acceso
- Alternar Bluetooth
- Reparar Bluetooth

Úsalas al configurar o reparar la conectividad.

## 13. Menú Pantalla

El menú Pantalla cambia el aspecto del cliente web.

### Tablero

Selecciona el color o el tema del tablero. Algunos ejemplos son Azul, Verde,
Metal, Madera natural, Periódico, Suave y Madera.

### Piezas

Selecciona el juego de piezas: Cburnett, Chessnut, Fantasy o Merida (el
predeterminado).

### Tema

Selecciona el tema de la interfaz web:

- Oscuro
- Claro
- Según la hora
- Automático

### Reloj de agujas

Con el aspecto «Marfil y negro», los relojes de la página de la partida pueden
tener agujas y una bandera, con cifras pequeñas debajo o sin ellas. Hace falta
un tiempo fijo para toda la partida, por ejemplo 15 minutos; con cualquier otro
ritmo se quedan las cifras. A las 6 el tiempo se ha agotado: cae la bandera, el
anillo se pone rojo y suena un gong en el ordenador de ajedrez. «Sonidos del reloj de agujas»
permite elegir gong, tictac, ambos o ninguno.

### Pantalla encendida durante la partida

Solo en móviles y ordenadores de la red. Mientras hay una partida en curso y esta
página está a la vista, la pantalla no se apaga ni aparece el salvapantallas.
Termina tras una hora sin jugadas ni toques. El navegador recuerda la elección
para este dispositivo. En Safari y en un iPhone o iPad no es posible sin HTTPS;
el mosaico lo indica entonces.

## 14. Procedimientos habituales

### Continuar desde una posición PGN en un tablero electrónico físico

1. Carga o juega una partida para que la lista de jugadas PGN esté visible.
2. Haz clic en la jugada del PGN que lleva a la posición que quieres.
3. Abre Posición > Fijar posición.
4. Coloca las piezas físicas para que coincidan con la posición seleccionada.
5. Espera a que PicoChess confirme la posición.
6. Elige Jugar, Análisis u otro modo.

### Empezar desde una posición que ya está en el tablero electrónico

1. Pon la posición en el tablero físico.
2. Abre Posición.
3. Establece el turno, el lado del tablero, Chess960 y los derechos de enroque.
4. Elige Escanear.
5. Sigue jugando o analizando desde la posición escaneada.

### Analizar una partida terminada

1. Abre o termina una partida.
2. Haz clic en las jugadas de la lista PGN para examinar las posiciones.
3. Elige Modo > Análisis para que el motor analice desde la posición
   seleccionada.
4. Usa la zona de análisis y la lista PGN para recorrer la partida.

### Guardar o exportar una partida

1. Usa Partida > Guardar para guardar en una ranura de PicoChess.
2. Usa Partida > Descargar PGN para descargar el PGN a través del navegador.
3. Usa antes Partida > Finalizar partida si necesitas establecer el resultado
   manualmente.

## 15. Solución de problemas

### El tablero web y el tablero físico no coinciden

Usa Posición > Escanear si el tablero físico es el correcto.

Usa Posición > Fijar posición si la posición web/PGN es la correcta y quieres
colocar el tablero físico para que coincida con ella.

### El motor no mueve

Comprueba que estás en un modo de juego como Jugar o Práctica. En Análisis,
Introducir jugadas · Pistas, Introducir jugadas · Eval., Partida para dos y
Reproducir PGN, el motor puede analizar u observar sin jugar como tu rival.

### La lista de jugadas PGN parece incorrecta

Haz una jugada solo después de que PicoChess haya sincronizado la posición. Si
estás usando Fijar posición, espera la confirmación de la configuración de
posición antes de continuar.

### No hay sonido

Comprueba Sistema > Volumen, Voz del ordenador, Voz del jugador, Sonido en este dispositivo y Sistema de audio. Si usas el audio Nativo en Wayland/PipeWire, puede
que el sistema necesite la compatibilidad ALSA de PipeWire correspondiente y que
haya que reiniciar PicoChess.

### Un teléfono remoto parece reproducir el audio en la Raspberry Pi

Si el teléfono está conectado a la Raspberry Pi por Bluetooth, el audio del
teléfono puede estar redirigiéndose a los altavoces de la Pi. Desconecta el audio
Bluetooth antes de probar el audio web remoto.

## 16. Glosario

### Backend

El programa PicoChess que se ejecuta en la Raspberry Pi o en el ordenador
anfitrión.

### Tablero electrónico

Un tablero de ajedrez electrónico como DGT, Certabo, ChessLink, ChessNut o
iChessOne.

### Motor

El programa de ajedrez que calcula jugadas o análisis.

### FEN

Una descripción en texto de una posición de ajedrez, que incluye las piezas, el
turno, los derechos de enroque, la casilla de captura al paso y los contadores de
jugadas.

### PGN

Un formato de texto para anotar una partida de ajedrez y su lista de jugadas.

### Media jugada

La jugada de un solo bando. La jugada de las blancas es una media jugada; la
respuesta de las negras es otra media jugada.

### PicoTutor

El componente tutor de PicoChess, que puede observar, entrenar, evaluar y
comentar partidas.
