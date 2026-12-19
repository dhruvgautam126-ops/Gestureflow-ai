# Preserve MediaPipe, Flogger, Vosk, CameraX, and all GestureFlow Android runtime classes
-keep class com.gestureflow.ai.** { *; }
-keep class com.google.mediapipe.** { *; }
-keepclassmembers class com.google.mediapipe.** { *; }
-keep class com.google.common.flogger.** { *; }
-dontwarn com.google.common.flogger.**
-keep class com.google.protobuf.** { *; }
-keep class org.tensorflow.** { *; }
-dontwarn com.google.mediapipe.**
-dontwarn com.google.protobuf.**
-dontwarn org.tensorflow.**
-dontwarn com.google.auto.value.**
-keep class org.vosk.** { *; }
-keep class com.sun.jna.** { *; }
-dontwarn org.vosk.**
-dontwarn com.sun.jna.**
-dontwarn java.awt.**
-dontwarn javax.lang.model.**
-keep class androidx.camera.** { *; }
-keep class androidx.startup.InitializationProvider { *; }
-keep class * implements androidx.startup.Initializer { <init>(...); }
-keep class * implements androidx.camera.core.CameraXConfig$Provider { <init>(); }
-keep class * extends androidx.core.app.CoreComponentFactory { *; }
-keep interface com.google.common.util.concurrent.ListenableFuture { *; }
-dontwarn androidx.camera.**
-dontwarn com.google.errorprone.**
-dontwarn com.google.j2objc.**
-dontwarn org.checkerframework.**
-dontwarn org.jspecify.**
-dontwarn javax.annotation.**
-dontwarn sun.misc.**
-keepattributes Exceptions,InnerClasses,Signature,Deprecated,SourceFile,LineNumberTable,*Annotation*,EnclosingMethod

# Remove verbose debug logs in release builds
-assumenosideeffects class android.util.Log {
    public static int d(...);
    public static int v(...);
    public static int i(...);
}
