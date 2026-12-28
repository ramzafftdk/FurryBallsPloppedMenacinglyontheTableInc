plugins {
    id("com.android.application")
}

android {
    namespace = "com.example.smsrelay"
    compileSdk = 36

    defaultConfig {
        applicationId = "com.example.smsrelay"
        minSdk = 26
        targetSdk = 36
        versionCode = 1
        versionName = "0.1"
    }

    buildTypes {
        release {
            isMinifyEnabled = false
        }
    }
}
