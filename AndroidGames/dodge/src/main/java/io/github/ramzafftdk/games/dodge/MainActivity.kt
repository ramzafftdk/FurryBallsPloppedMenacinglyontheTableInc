package io.github.ramzafftdk.games.dodge

import android.app.Activity
import android.os.Bundle
import io.github.ramzafftdk.games.common.drawEdgeToEdge

class MainActivity : Activity() {
    private lateinit var game: DodgeView

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        drawEdgeToEdge()
        game = DodgeView(this)
        setContentView(game)
    }

    override fun onPause() {
        super.onPause()
        game.pause()
    }
}
