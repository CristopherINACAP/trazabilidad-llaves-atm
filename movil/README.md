# Sistema de Trazabilidad para Llaves ATM: app móvil (Flutter)

App Android para vigilantes: turno, retiro por código de barras, mis llaveros, traspaso con QR y geocerca, devolución e historial.
Toda regla de negocio vive en el backend Django: la app solo consume la API REST (`/api/...`).

## Estructura

| Carpeta | Contenido |
|---|---|
| `lib/app/` | tema visual (misma paleta del panel web) y estado de sesión |
| `lib/servicios/` | cliente de la API, almacenamiento seguro del token y GPS |
| `lib/pantallas/` | servidor, login, inicio, iniciar turno, escáner, mis llaveros, traspaso (emitir / recibir), historial |
| `lib/widgets/` | componentes reutilizables |
| `test/` | pruebas de modelos y de la pantalla de login |

## Compilar la APK

```powershell
cd C:\Proyecto_completo\movil
flutter pub get
flutter test
flutter build apk --release
```
La APK queda en `build\app\outputs\flutter-apk\app-release.apk`.

El equipo usa el JDK 24, configurado con `flutter config --jdk-dir`, con Gradle 8.14.3 y Kotlin 2.2.

## Instalar en los teléfonos Android

1. **Copiar la APK al teléfono.** Use una de estas opciones:
   - Cable USB: copiar `app-release.apk` a la carpeta *Descargas* del teléfono.
   - Google Drive o correo: subir el archivo y abrirlo desde el teléfono.
2. **Permitir la instalación.** Al abrir el archivo, Android pedirá autorizar "Instalar apps desconocidas" para la app desde la que lo abrió (Archivos, Drive o Chrome). Actívelo y vuelva atrás.
3. **Instalar.** Pulse *Instalar*. Si aparece *Play Protect*, elija *Instalar de todas formas*: la app no está publicada en Play Store.
4. **Configurar el servidor.** La primera vez se pide la dirección del servidor, por ejemplo `https://<usuario>.pythonanywhere.com`. Use *Probar conexión* y luego *Guardar y continuar*.
5. **Ingresar** con el usuario del vigilante (`jsoto` en un teléfono y `mcontreras` en el otro).
6. **Aceptar los permisos** cuando se soliciten:
   - **Cámara**, para escanear llaveros y códigos QR.
   - **Ubicación precisa** ("Mientras se usa la app"), para la geocerca de traspasos.

Para actualizar la app, instale la nueva APK encima de la anterior. Se conservan la dirección del servidor y la sesión.

## Prueba en red local (opcional)

Si el servidor Django corre en un PC de la misma red Wi-Fi:
```powershell
# en backend\.env agregar la IP del PC a ALLOWED_HOSTS, por ejemplo: ALLOWED_HOSTS=localhost,127.0.0.1,192.168.1.50
.\.venv\Scripts\python.exe manage.py runserver 0.0.0.0:8000
```
En la app, configure el servidor como `http://192.168.1.50:8000`.

## Lector integrado de los handhelds Zebra (TC26)

La app usa el lector de códigos de barras de los equipos Zebra mediante **DataWedge** (viene instalado):

- Al abrirse, la app crea sola el perfil `LlavesATM` en DataWedge: salida por Intent (broadcast
  `com.custodiaatm.custodia_atm.LECTURA`), sin teclado, Code 128 y QR habilitados. No hay que configurar cada equipo.
- **Inicio:** apretar el gatillo sobre la etiqueta de un llavero abre su ficha para retirarlo; sobre el QR de otro
  vigilante abre la recepción del traspaso.
- **Escáner (cámara abierta):** el gatillo también sirve y cierra el escáner con el código leído.
- En la huella del traspaso queda como método de lectura `lector` (equivale a la cámara: sin alerta).
- En teléfonos sin DataWedge la app sigue usando la cámara.

Simular el gatillo en un emulador:

```
adb shell am broadcast -a com.custodiaatm.custodia_atm.LECTURA --es com.symbol.datawedge.data_string ATM-CEN-001
```

Si en un equipo el gatillo no responde: DataWedge → Perfiles → `LlavesATM` debe estar habilitado y asociado a
`com.custodiaatm.custodia_atm`; con "Salida de Intent" activa y "Salida de teclado" desactivada.
