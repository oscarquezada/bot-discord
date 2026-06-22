# 🧟 PZ-Admin — Centro de Administración para Project Zomboid RP

**PZ-Admin** es una aplicación integrada en Python diseñada para ejecutarse en una **Raspberry Pi** (u otro servidor Linux) que actúa como puente de control, registro y automatización para un servidor de **Project Zomboid (Build 42 / Build 41)** alojado en un **PC con Windows** en la misma red local.

Este bot permite coordinar de manera robusta y visual (mediante Embeds interactivos en Discord):
- ⚔️ Declaraciones de guerras entre facciones con estados automatizados y tiempos de cooldown.
- 🧟 Ciclos y alertas de migraciones de hordas en tiempo real.
- 💀 Registro manual y contextualización de muertes PvP (identificando si hubo guerra o horda).
- 🔄 Secuencias seguras de reinicio automático del servidor PZ sincronizadas con Discord.
- 💬 Retransmisión del chat General e in-game a Discord (sin mods).
- 👤 Control e historial de cuentas de jugadores e infracciones por múltiples personajes.

---

## 🛠️ Requisitos de Infraestructura
1. **Servidor del Juego:** Un PC Windows corriendo el servidor dedicado de Project Zomboid.
2. **Servidor del Bot:** Una Raspberry Pi (o Linux similar) conectada a la misma red local (LAN) que el PC de Windows.
3. **Bot de Discord:** Una cuenta de desarrollador en Discord para instanciar el bot.

---

## 📖 GUÍA PASO A PASO DE CONFIGURACIÓN

---

### Paso 1: Configurar el Servidor RCON de Project Zomboid
Para que el bot pueda enviar comandos in-game (enviar advertencias de reinicio, guardar el mapa o apagar el servidor de forma segura), es necesario habilitar RCON en el servidor PZ.

1. Navega en tu PC Windows a la carpeta donde se guardan las configuraciones de tu servidor PZ (típicamente `C:/Users/TuUsuario/Zomboid/Server/`).
2. Abre el archivo de configuración `.ini` de tu servidor (ej: `servertest.ini`).
3. Busca y edita las siguientes líneas:
   ```ini
   RCONEnabled=true
   RCONPort=27015
   RCONPassword=TuContraseñaSeguraRCON
   ```
   *Nota: Recuerda cambiar `TuContraseñaSeguraRCON` por una frase secreta.*
4. Si tienes habilitado el Firewall de Windows en el PC del juego, crea una **Regla de Entrada**:
   - **Tipo:** Puerto
   - **Protocolo:** TCP
   - **Puerto:** `27015`
   - **Acción:** Permitir la conexión (preferiblemente restringido a la IP de la Raspberry Pi).

---

### Paso 2: Configurar OpenSSH en Windows
El bot necesita leer los logs del servidor PZ (`server-console.txt` y `chat.txt`) que se generan en el PC Windows. Para ello, nos conectamos vía SSH usando el servidor seguro nativo de Windows.

1. **Habilitar OpenSSH Server en Windows 10/11:**
   - Abre `Configuración` → `Aplicaciones` → `Características opcionales`.
   - Haz clic en `Agregar una característica`.
   - Busca **Servidor OpenSSH** (OpenSSH Server) e instálalo.
2. **Iniciar y Automatizar el servicio SSH:**
   - Abre la aplicación **Servicios** de Windows (presiona `Win + R`, escribe `services.msc` y pulsa Enter).
   - Busca **OpenSSH SSH Server**.
   - Haz clic derecho sobre él, entra a `Propiedades`.
   - Cambia el *Tipo de inicio* a **Automático**.
   - Haz clic en **Iniciar** y luego en *Aceptar*.
3. **Habilitar puerto en el Firewall:**
   - Abre PowerShell como Administrador y ejecuta:
     ```powershell
     New-NetFirewallRule -Name "SSH" -DisplayName "OpenSSH Server (Port 22)" -Direction Inbound -Action Allow -Protocol TCP -LocalPort 22
     ```
4. **Prueba rápida:** Abre una terminal en tu Raspberry Pi e intenta conectarte:
   ```bash
   ssh tu_usuario_windows@IP_DEL_PC_WINDOWS
   ```
   *Ingresa tu contraseña de Windows cuando sea requerida.*

---

### Paso 3: Crear el Bot en Discord y Obtener Credenciales
1. Entra al [Portal de Desarrolladores de Discord](https://discord.com/developers/applications).
2. Haz clic en **New Application**, dale un nombre (ej: `PZ RP Admin`) y presiona *Create*.
3. Ve a la pestaña **Bot** en el menú izquierdo:
   - Haz clic en **Reset Token** y copia el token generado. *(Guárdalo, lo necesitarás en `config.yaml`)*.
   - Activa los siguientes **Privileged Gateway Intents** (obligatorio para el correcto funcionamiento):
     - **PRESENCE INTENT**
     - **SERVER MEMBERS INTENT**
     - **MESSAGE CONTENT INTENT**
4. Ve a la pestaña **OAuth2** → **URL Generator**:
   - En *Scopes*, marca la casilla `bot` y `applications.commands`.
   - En *Bot Permissions*, marca los permisos necesarios (típicamente `Administrator` o permisos de leer mensajes, enviar mensajes, incrustar enlaces, ver canales, gestionar roles y mencionar a everyone).
   - Copia la URL generada al final de la página, pégala en tu navegador e invita al bot a tu servidor de Discord.
5. **Obtener IDs en Discord:**
   - En tu cliente de Discord, ve a *Ajustes de usuario* → *Avanzado* → Activa el **Modo Desarrollador**.
   - Haz clic derecho sobre tu Servidor de Discord → **Copiar ID** *(guild_id)*.
   - Haz clic derecho sobre el rol de Administradores → **Copiar ID** *(admin_role_id)*.
   - Haz clic derecho sobre tu usuario → **Copiar ID** *(main_admin_discord_id)*.
   - Haz clic derecho sobre el rol de Líderes de Facción → **Copiar ID** *(faction_leader_role_id)*.
   - Haz clic derecho sobre cada uno de los canales dedicados y copia sus IDs correspondientes.

---

### Paso 4: Configurar Tarea de Inicio en el Programador de Tareas (Windows)
Dado que a las **00:00** el bot apaga el servidor PZ enviando el comando `quit` vía RCON de forma segura, necesitamos un mecanismo en Windows que detecte que el servidor se cerró y lo vuelva a iniciar a las **00:03**.

1. Abre el **Programador de Tareas** de Windows (`taskschd.msc`).
2. En el panel derecho, haz clic en **Crear tarea básica...**:
   - **Nombre:** `Iniciar Servidor Project Zomboid`
   - **Desencadenador:** Diariamente
   - **Hora de inicio:** Pon las **00:03:00** (así das 3 minutos para que el apagado por RCON se complete).
   - **Acción:** Iniciar un programa.
   - **Programa o script:** Selecciona el archivo `.bat` con el que normalmente arrancas tu servidor dedicado (ej: `StartServer64.bat`).
   - **Iniciar en (opcional):** Es **CRÍTICO** rellenar este campo con la ruta de la carpeta que contiene tu `.bat` (ej: `C:\Program Files (x86)\Steam\steamapps\common\ProjectZomboidDedicatedServer\`). Si no lo haces, el script fallará al buscar los archivos del juego.
3. Haz clic en **Finalizar**.
4. Haz doble clic en la tarea creada para abrir sus propiedades:
   - En la pestaña *General*, marca la opción **Ejecutar tanto si el usuario inició sesión como si no** (para evitar que se cierre la consola al cerrar tu sesión de Windows).
   - Asegúrate de marcar **Ejecutar con los privilegios más altos**.
   - En la pestaña *Configuración*, desmarca "Detener la tarea si se ejecuta durante más de..." para que el servidor pueda quedar abierto las 24 horas.

---

### Paso 5: Instalar y Configurar el Bot en la Raspberry Pi
1. Conéctate a tu Raspberry Pi por SSH y clona el proyecto en tu carpeta de preferencia:
   ```bash
   git clone <url_de_este_repositorio> pz-admin
   cd pz-admin
   ```
2. Ejecuta el instalador automático. Este script instalará Python 3, sus dependencias, creará el entorno virtual y configurará un servicio `systemd` para que el bot corra permanentemente:
   ```bash
   chmod +x install.sh
   ./install.sh
   ```
3. Copia la plantilla de configuración e ingresa tus datos (IPs, contraseñas RCON, credenciales SSH de Windows y IDs de Discord):
   ```bash
   cp config.yaml.example config.yaml # O edita el config.yaml ya generado
   nano config.yaml
   ```
   *Completa todos los campos marcados como `CAMBIAR`.*

4. Inicia el bot en segundo plano mediante systemd:
   ```bash
   sudo systemctl enable pzadmin
   sudo systemctl start pzadmin
   ```
5. Revisa que el bot haya encendido correctamente y no muestre errores de conexión:
   ```bash
   sudo journalctl -u pzadmin -f
   ```

---

## 🎮 COMANDOS DISCORD DISPONIBLES (SLASH COMMANDS)

### 🏴 Facciones (`/faccion`)
- `/faccion crear <nombre> <descripcion>` - Registra una nueva facción en la base de datos (Admin).
- `/faccion lista` - Lista todas las facciones sobrevivientes activas y sus cantidades de miembros.
- `/faccion info <nombre>` - Muestra información detallada de una facción y la lista de sus líderes y miembros RP.
- `/faccion lider <faccion> <@usuario>` - Otorga el rol de Discord al usuario y lo registra como líder de esa facción en la DB (Admin).
- `/faccion disolver <nombre>` - Disuelve la facción seleccionada y libera a sus miembros (Admin).

### ⚔️ Guerras (`/guerra`)
- `/guerra declarar` - Abre una interfaz premium interactiva con dropdowns para seleccionar la facción defensora (y la atacante si eres Admin), abriendo un formulario Modal para detallar el Casus Belli. (Admin y Líderes).
- `/guerra estado` - Muestra los conflictos activos in-game y los que están en periodo de preparación (24h), detallando la cuenta regresiva exacta.
- `/guerra historial` - Lista las últimas guerras finalizadas y los tratados de paz vigentes.
- `/guerra cancelar <id> <motivo>` - Cancela una declaración de guerra que aún está en fase de preparación (Admin).

### 🧟 Migraciones (`/migracion`)
- `/migracion proxima` - Muestra la cuenta regresiva en horas reales e in-game para el impacto de la próxima horda masiva.
- `/migracion estado` - Consulta si hay una migración activa en curso y sus riesgos.
- `/migracion historial` - Muestra el registro histórico de las últimas hordas que cruzaron el mapa.
- `/migracion programar <fecha_hora>` - Ajusta la fecha exacta para la siguiente migración (Formato: `AAAA-MM-DD HH:MM` Hora Chile) (Admin).
- `/migracion iniciar` - Fuerza de manera inmediata el inicio de una migración de horda, pingea a la comunidad y desactiva las alertas previas (Admin).
- `/migracion finalizar` - Concluye la horda activa y calcula automáticamente la fecha de la siguiente migración para dentro de 30 días in-game (60 horas reales) (Admin).

### 💀 PvP (`/pvp`)
- `/pvp registrar` - Abre un completo formulario para registrar muertes PvP. Permite introducir atacante, víctima, hora del suceso (vacío para ahora) y notas adicionales.
  *El bot calcula automáticamente de forma inteligente si en esa fecha precisa había un estado de guerra activa entre las facciones o si estaba activa una migración de hordas, catalogando la muerte en el embed del canal `#registro-pvp`.* (Admin).
- `/pvp historial` - Lista las últimas bajas PvP registradas en el servidor (Admin).
- `/pvp stats <faccion>` - Muestra una tabla comparativa con las bajas de una facción, sus muertes sufridas, su K/D ratio y cuántas de sus bajas ocurrieron durante guerras, migraciones o en tiempos de paz RP (Admin).

### 📅 Eventos RP (`/evento`)
- `/evento crear <titulo> <descripcion> [tipo] [fecha_hora]` - Registra un evento RP en el servidor y envía un Embed informativo al canal de `#eventos` (Solo Admin Principal).
- `/evento iniciar <id>` - Da inicio oficial al evento, actualiza el color del embed original y envía un ping global de aviso (Solo Admin Principal).
- `/evento finalizar <id>` - Concluye el evento y archiva el registro (Solo Admin Principal).
- `/evento lista` - Muestra todos los eventos que están activos o programados a futuro.

### 👤 Control de Personajes (`/personaje`)
- `/personaje registrar <pz_username> <nombre_personaje> <@usuario_discord> [faccion]` - Registra o actualiza el personaje RP actual de un jugador.
  *Si el jugador ya tenía un personaje anterior registrado en esa cuenta de Zomboid, este se desplaza automáticamente a una tabla de historial para auditorías.* (Admin).
- `/personaje buscar <nombre>` - Busca en toda la base de datos (personajes activos e histórico) para saber a qué cuenta PZ y usuario de Discord le pertenece un nombre RP (Admin).
- `/personaje infracciones` - Escanea la base de datos y lista todas aquellas cuentas de Project Zomboid que han utilizado más de un personaje RP en el servidor (excluyendo a las cuentas exentas del staff), ayudando a controlar infracciones de "multichar" (Admin).

### 🖥️ Consola y Administración (`/servidor`)
- `/servidor estado` - Muestra si la conexión RCON del bot hacia el servidor PZ en Windows funciona, los jugadores conectados y calcula el tiempo de Uptime desde el último reinicio diario (Admin).
- `/servidor jugadores` - Lista a los jugadores conectados in-game en tiempo real cruzando sus cuentas de PZ con sus personajes RP registrados en la base de datos (Admin).
- `/servidor mensaje <texto>` - Envía un mensaje por el chat global in-game con un prefijo del sistema (Admin).
- `/servidor reiniciar` - Fuerza de manera instantánea el guardado del servidor (`save`) y un apagado seguro (`quit`) vía RCON, levantando la rutina de monitoreo para avisar en Discord cuando vuelva a estar encendido (Solo Admin Principal).

---

## 📂 Estructura de Archivos del Proyecto
```
pz-admin/
├── bot/
│   ├── main.py                    # Punto de entrada y configuración del bot
│   ├── config.py                  # Validador de config.yaml
│   ├── database.py                # Modelos y consultas SQLite
│   ├── utils.py                   # Decoradores de permisos y conversor horario
│   │
│   ├── cogs/                      # Comandos Slash del Bot
│   │   ├── factions.py            # /faccion
│   │   ├── wars.py                # /guerra
│   │   ├── migrations.py          # /migracion
│   │   ├── pvp.py                 # /pvp
│   │   ├── events_rp.py           # /evento
│   │   ├── characters.py          # /personaje
│   │   └── server_admin.py        # /servidor
│   │
│   └── services/                  # Servicios en segundo plano
│       ├── rcon_client.py         # Cliente asíncrono RCON
│       ├── log_reader.py          # Lector SSH y parser de logs
│       ├── scheduler.py           # Programador APScheduler (avisos y reinicios)
│       ├── war_manager.py         # Control de estados de guerra y cooldowns
│       ├── migration_manager.py   # Control de ciclos de horda
│       └── discord_notifier.py    # Constructor de Embeds premium
│
├── data/
│   └── pzadmin.db                 # Base de datos SQLite
│
├── logs/
│   └── pzadmin.log                # Historial de logs del bot
│
├── config.yaml                    # Archivo de configuración
├── requirements.txt               # Librerías de Python requeridas
├── install.sh                     # Script Bash de instalación automática
├── pzadmin.service                # Plantilla de servicio para systemd
└── README.md                      # Documentación del sistema
```
