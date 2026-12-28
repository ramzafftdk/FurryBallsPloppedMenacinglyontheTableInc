// Seven small games plus the code they share. No libraries beyond Android itself.
plugins {
    id("com.android.application") version "9.3.1" apply false
    id("com.android.library") version "9.3.1" apply false
}

// Android refuses an update signed with a different key ("App not installed"). The Android tools can
// keep their development key in more than one settings folder, so always use the one in ~/.android
// when it exists, and each new version installs over the last.
val developmentKey = File(System.getProperty("user.home"), ".android/debug.keystore")
subprojects {
    plugins.withId("com.android.application") {
        extensions.configure<com.android.build.api.dsl.ApplicationExtension> {
            if (developmentKey.isFile) signingConfigs.getByName("debug").storeFile = developmentKey
        }
    }
}
