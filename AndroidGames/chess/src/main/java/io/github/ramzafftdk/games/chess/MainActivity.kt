package io.github.ramzafftdk.games.chess

import android.app.Activity
import android.os.Bundle
import io.github.ramzafftdk.games.common.drawEdgeToEdge

class MainActivity : Activity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        drawEdgeToEdge()
        setContentView(ChessView(this))
    }
}
