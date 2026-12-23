package io.github.ramzafftdk.games.common

/** Tracks which [PillButton] a finger went down on, so a button only fires if the finger lifts on it too. */
class ButtonTracker(private val buttons: () -> List<PillButton>) {
    private var pressed: PillButton? = null

    /** Returns true if the finger went down on a button. */
    fun down(x: Float, y: Float): Boolean {
        pressed = buttons().firstOrNull { it.contains(x, y) }?.also { it.pressed = true }
        return pressed != null
    }

    /** Returns the button that was tapped, if the finger lifted on the same button it went down on. */
    fun up(x: Float, y: Float): PillButton? {
        val button = pressed ?: return null
        pressed = null
        button.pressed = false
        return if (button.contains(x, y)) button else null
    }

    fun cancel() {
        pressed?.pressed = false
        pressed = null
    }
}
