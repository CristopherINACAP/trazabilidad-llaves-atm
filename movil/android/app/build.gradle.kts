import java.io.FileInputStream
import java.util.Properties

plugins {
    id("com.android.application")
    id("kotlin-android")
    // The Flutter Gradle Plugin must be applied after the Android and Kotlin Gradle plugins.
    id("dev.flutter.flutter-gradle-plugin")
}

// Clave de firma propia (android/key.properties + llaves-atm-release.jks). Respaldarla: sin ella
// no se puede publicar una actualización que se instale encima de la app ya instalada.
val propiedadesFirma = Properties().apply {
    val archivo = rootProject.file("key.properties")
    if (archivo.exists()) load(FileInputStream(archivo))
}

android {
    namespace = "com.custodiaatm.custodia_atm"
    compileSdk = flutter.compileSdkVersion
    ndkVersion = flutter.ndkVersion

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_11
        targetCompatibility = JavaVersion.VERSION_11
        // Requerido por flutter_local_notifications (notificaciones de traspasos programados).
        isCoreLibraryDesugaringEnabled = true
    }

    kotlinOptions {
        jvmTarget = JavaVersion.VERSION_11.toString()
    }

    defaultConfig {
        // TODO: Specify your own unique Application ID (https://developer.android.com/studio/build/application-id.html).
        applicationId = "com.custodiaatm.custodia_atm"
        // You can update the following values to match your application needs.
        // For more information, see: https://flutter.dev/to/review-gradle-config.
        minSdk = 24
        targetSdk = flutter.targetSdkVersion
        versionCode = flutter.versionCode
        versionName = flutter.versionName
        // HTTP sin cifrar solo para pruebas en red local: compilar con LLAVES_PERMITIR_HTTP=true.
        // La APK de producción (por defecto) solo habla HTTPS.
        manifestPlaceholders["permitirHttp"] = System.getenv("LLAVES_PERMITIR_HTTP") ?: "false"
    }

    signingConfigs {
        create("produccion") {
            if (propiedadesFirma.containsKey("storeFile")) {
                storeFile = file(propiedadesFirma["storeFile"] as String)
                storePassword = propiedadesFirma["storePassword"] as String
                keyAlias = propiedadesFirma["keyAlias"] as String
                keyPassword = propiedadesFirma["keyPassword"] as String
            }
        }
    }

    buildTypes {
        release {
            signingConfig = if (propiedadesFirma.containsKey("storeFile")) signingConfigs.getByName("produccion")
                            else signingConfigs.getByName("debug")
        }
    }
}

flutter {
    source = "../.."
}

dependencies {
    coreLibraryDesugaring("com.android.tools:desugar_jdk_libs:2.1.4")
}
