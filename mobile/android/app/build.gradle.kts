plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

android {
    namespace = "com.gestureflow.ai"
    compileSdk = 34

    defaultConfig {
        applicationId = "com.gestureflow.ai"
        minSdk = 24
        targetSdk = 34
        versionCode = 33
        versionName = "2.0.33"

        ndk {
            abiFilters += listOf("arm64-v8a", "armeabi-v7a", "x86_64", "x86")
        }
    }

    signingConfigs {
        create("release") {
            val envPath = System.getenv("GESTUREFLOW_KEYSTORE_PATH")
            val ksFile = if (!envPath.isNullOrBlank()) file(envPath) else rootProject.file("keystore/gestureflow-community.p12")
            storeFile = ksFile
            storeType = "PKCS12"
            storePassword = System.getenv("GESTUREFLOW_KEYSTORE_PASS") ?: "gestureflow-community"
            keyAlias = System.getenv("GESTUREFLOW_KEY_ALIAS") ?: "gestureflow"
            keyPassword = System.getenv("GESTUREFLOW_KEY_PASS") ?: "gestureflow-community"
            enableV1Signing = true
            enableV2Signing = true
            enableV3Signing = true
        }
    }

    buildTypes {
        release {
            if (System.getenv("GESTUREFLOW_SKIP_GRADLE_SIGN") != "true") {
                signingConfig = signingConfigs.getByName("release")
            }
            isMinifyEnabled = true
            isShrinkResources = true
            proguardFiles(
                getDefaultProguardFile("proguard-android-optimize.txt"),
                "proguard-rules.pro",
            )
        }
    }

    androidResources {
        noCompress += listOf("task", "tflite", "lite")
    }

    sourceSets {
        getByName("main") {
            assets.srcDirs("src/main/assets", "../../../models/gesture")
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    kotlinOptions {
        jvmTarget = "17"
    }

    packaging {
        jniLibs {
            useLegacyPackaging = true
            pickFirsts += listOf("**/libc++_shared.so", "**/libjnidispatch.so")
        }
    }
}

dependencies {
    implementation("androidx.core:core-ktx:1.13.1")
    implementation("androidx.appcompat:appcompat:1.7.0")
    implementation("androidx.camera:camera-core:1.3.4")
    implementation("androidx.camera:camera-camera2:1.3.4")
    implementation("androidx.camera:camera-lifecycle:1.3.4")
    implementation("androidx.camera:camera-view:1.3.4")
    implementation("com.google.mediapipe:tasks-vision:0.10.14")
    implementation("com.alphacephei:vosk-android:0.3.47")
}
