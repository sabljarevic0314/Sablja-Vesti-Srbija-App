package com.sablja.sablja_vesti_srbija

import android.os.Build
import io.flutter.embedding.android.FlutterActivity

class MainActivity : FlutterActivity() {
    override fun onResume() {
        super.onResume()
        fastestDisplayMode()
    }

    /** Many phones keep an app at 60 Hz unless it asks for more, and Flutter does not ask: take the highest rate at the current resolution. */
    @Suppress("DEPRECATION") // Activity.getDisplay needs Android 11
    private fun fastestDisplayMode() {
        val display = windowManager.defaultDisplay
        val now = display.mode
        val best = display.supportedModes
            .filter { it.physicalWidth == now.physicalWidth && it.physicalHeight == now.physicalHeight }
            .maxByOrNull { it.refreshRate } ?: return
        if (window.attributes.preferredDisplayModeId != best.modeId) {
            window.attributes = window.attributes.apply { preferredDisplayModeId = best.modeId }
        }
        // Android 15 may otherwise lower the rate to save power
        if (Build.VERSION.SDK_INT >= 35) window.isFrameRatePowerSavingsBalanced = false
    }
}
