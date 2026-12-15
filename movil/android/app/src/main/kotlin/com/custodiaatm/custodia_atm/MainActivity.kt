package com.custodiaatm.custodia_atm

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.EventChannel
import io.flutter.plugin.common.MethodChannel

/**
 * Lector de códigos de barras integrado de los handhelds Zebra (p. ej. TC26) mediante DataWedge.
 *
 * DataWedge entrega cada lectura como un broadcast con la acción [ACCION_LECTURA]; la app la reenvía
 * a Flutter por un EventChannel. Al iniciar, la app crea/actualiza su perfil de DataWedge (salida por
 * Intent, sin teclado, Code 128 y QR habilitados) para no configurar cada equipo a mano.
 *
 * Prueba sin Zebra (emulador):
 *   adb shell am broadcast -a com.custodiaatm.custodia_atm.LECTURA --es com.symbol.datawedge.data_string ATM-CEN-001
 */
class MainActivity : FlutterActivity() {
    companion object {
        private const val CANAL_METODOS = "llaves_atm/lector"
        private const val CANAL_LECTURAS = "llaves_atm/lector/lecturas"
        private const val PAQUETE_DATAWEDGE = "com.symbol.datawedge"
        private const val ACCION_DATAWEDGE = "com.symbol.datawedge.api.ACTION"
        private const val EXTRA_DATOS = "com.symbol.datawedge.data_string"
        private const val PERFIL = "LlavesATM"
    }

    private val accionLectura: String get() = "$packageName.LECTURA"
    private var receptor: BroadcastReceiver? = null

    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        val mensajero = flutterEngine.dartExecutor.binaryMessenger

        MethodChannel(mensajero, CANAL_METODOS).setMethodCallHandler { llamada, resultado ->
            when (llamada.method) {
                "disponible" -> resultado.success(dataWedgeInstalado())
                "configurar" -> {
                    if (dataWedgeInstalado()) configurarPerfil()
                    resultado.success(dataWedgeInstalado())
                }
                else -> resultado.notImplemented()
            }
        }

        EventChannel(mensajero, CANAL_LECTURAS).setStreamHandler(object : EventChannel.StreamHandler {
            override fun onListen(argumentos: Any?, eventos: EventChannel.EventSink) {
                val r = object : BroadcastReceiver() {
                    override fun onReceive(contexto: Context, intent: Intent) {
                        val datos = intent.getStringExtra(EXTRA_DATOS)
                        if (!datos.isNullOrBlank()) eventos.success(datos.trim())
                    }
                }
                val filtro = IntentFilter(accionLectura).apply { addCategory(Intent.CATEGORY_DEFAULT) }
                // DataWedge es otra aplicación: el receptor debe aceptar broadcasts externos.
                if (Build.VERSION.SDK_INT >= 33) {
                    registerReceiver(r, filtro, Context.RECEIVER_EXPORTED)
                } else {
                    @Suppress("UnspecifiedRegisterReceiverFlag")
                    registerReceiver(r, filtro)
                }
                receptor = r
            }

            override fun onCancel(argumentos: Any?) {
                receptor?.let { runCatching { unregisterReceiver(it) } }
                receptor = null
            }
        })
    }

    override fun onDestroy() {
        receptor?.let { runCatching { unregisterReceiver(it) } }
        receptor = null
        super.onDestroy()
    }

    private fun dataWedgeInstalado(): Boolean = try {
        if (Build.VERSION.SDK_INT >= 33) {
            packageManager.getPackageInfo(PAQUETE_DATAWEDGE, PackageManager.PackageInfoFlags.of(0))
        } else {
            @Suppress("DEPRECATION")
            packageManager.getPackageInfo(PAQUETE_DATAWEDGE, 0)
        }
        true
    } catch (e: PackageManager.NameNotFoundException) {
        false
    }

    /** Crea el perfil de DataWedge asociado a esta app (y lo actualiza si ya existía). */
    private fun configurarPerfil() {
        val app = Bundle().apply {
            putString("PACKAGE_NAME", packageName)
            putStringArray("ACTIVITY_LIST", arrayOf("*"))
        }
        val lector = Bundle().apply {
            putString("PLUGIN_NAME", "BARCODE")
            putString("RESET_CONFIG", "true")
            putBundle("PARAM_LIST", Bundle().apply {
                putString("scanner_selection", "auto")
                putString("scanner_input_enabled", "true")
                putString("decoder_code128", "true")
                putString("decoder_qrcode", "true")
            })
        }
        val salidaIntent = Bundle().apply {
            putString("PLUGIN_NAME", "INTENT")
            putString("RESET_CONFIG", "true")
            putBundle("PARAM_LIST", Bundle().apply {
                putString("intent_output_enabled", "true")
                putString("intent_action", accionLectura)
                putString("intent_category", Intent.CATEGORY_DEFAULT)
                putString("intent_delivery", "2")            // 2 = broadcast
            })
        }
        val sinTeclado = Bundle().apply {
            putString("PLUGIN_NAME", "KEYSTROKE")
            putString("RESET_CONFIG", "true")
            putBundle("PARAM_LIST", Bundle().apply { putString("keystroke_output_enabled", "false") })
        }
        for (modo in listOf("CREATE_IF_NOT_EXIST", "UPDATE")) {
            val perfil = Bundle().apply {
                putString("PROFILE_NAME", PERFIL)
                putString("PROFILE_ENABLED", "true")
                putString("CONFIG_MODE", modo)
                putParcelableArray("APP_LIST", arrayOf(app))
                putParcelableArrayList("PLUGIN_CONFIG", arrayListOf(lector, salidaIntent, sinTeclado))
            }
            sendBroadcast(Intent(ACCION_DATAWEDGE).apply {
                setPackage(PAQUETE_DATAWEDGE)
                putExtra("com.symbol.datawedge.api.SET_CONFIG", perfil)
            })
        }
    }
}
