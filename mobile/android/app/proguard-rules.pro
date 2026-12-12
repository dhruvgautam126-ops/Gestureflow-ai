# Preserve MediaPipe, Vosk, CameraX, and all GestureFlow Android runtime classes
-keep class com.gestureflow.ai.** { *; }
-keep class com.google.mediapipe.** { *; }
-keep class com.google.protobuf.** { *; }
-dontwarn com.google.mediapipe.**
-dontwarn com.google.protobuf.**
-keep class org.vosk.** { *; }
-keep class com.sun.jna.** { *; }
-dontwarn org.vosk.**
-dontwarn com.sun.jna.**
-keep class androidx.camera.** { *; }
-dontwarn androidx.camera.**
-keepattributes *Annotation*,Signature,InnerClasses,EnclosingMethod

# Remove verbose debug logs in release builds
-assumenosideeffects class android.util.Log {
    public static int d(...);
    public static int v(...);
    public static int i(...);
}
