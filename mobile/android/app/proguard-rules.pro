# Preserve MediaPipe, Vosk, CameraX, and GestureFlow Android service entry points
-keep class com.gestureflow.ai.MainActivity { *; }
-keep class com.gestureflow.ai.BackgroundCursorService { *; }
-keep class com.gestureflow.ai.GestureFlowAccessibilityService { *; }
-keep class com.google.mediapipe.** { *; }
-dontwarn com.google.mediapipe.**
-keep class org.vosk.** { *; }
-keep class com.sun.jna.** { *; }
-dontwarn org.vosk.**
-keep class androidx.camera.** { *; }
-dontwarn androidx.camera.**

# Remove verbose debug logs in release builds
-assumenosideeffects class android.util.Log {
    public static int d(...);
    public static int v(...);
    public static int i(...);
}
