package io.github.ramzafftdk.games.wordsearch

import android.app.Activity
import android.os.Bundle
import io.github.ramzafftdk.games.common.drawEdgeToEdge

class MainActivity : Activity() {
    private var view: WordSearchView? = null

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        drawEdgeToEdge()
        setContentView(WordSearchView(this).also { view = it })
    }

    // The clock stops while the game is out of sight.
    override fun onPause() {
        super.onPause()
        view?.pause()
    }

    override fun onResume() {
        super.onResume()
        view?.resume()
    }
}
