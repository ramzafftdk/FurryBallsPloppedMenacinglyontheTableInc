plugins {
    id("com.android.application")
}

android {
    namespace = "io.github.ramzafftdk.games.wordsearch"
    compileSdk {
        version = release(37)
    }

    defaultConfig {
        applicationId = "io.github.ramzafftdk.games.wordsearch"
        minSdk = 26
        targetSdk = 37
        versionCode = 1
        versionName = "1.0"
    }

    buildTypes {
        release {
            optimization {
                enable = true
            }
            // Signed with this computer's development key so the APK installs straight away.
            signingConfig = signingConfigs.getByName("debug")
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
}

dependencies {
    implementation(project(":common"))
    testImplementation("junit:junit:4.13.2")
}
