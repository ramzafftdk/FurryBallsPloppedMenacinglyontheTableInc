package io.github.ramzafftdk.games.wordsearch

import android.content.Context
import android.graphics.Canvas
import android.graphics.Paint
import android.graphics.RectF
import android.graphics.Typeface
import android.view.HapticFeedbackConstants
import android.view.MotionEvent
import io.github.ramzafftdk.games.common.BestScore
import io.github.ramzafftdk.games.common.ButtonTracker
import io.github.ramzafftdk.games.common.GameView
import io.github.ramzafftdk.games.common.Palette
import io.github.ramzafftdk.games.common.PillButton
import io.github.ramzafftdk.games.common.Stopwatch
import io.github.ramzafftdk.games.common.formatTime
import kotlin.math.ceil
import kotlin.math.min
import kotlin.random.Random
import io.github.ramzafftdk.games.common.R as CommonR

class WordSearchView(context: Context) : GameView(context) {
    private val prefs = context.getSharedPreferences("settings", Context.MODE_PRIVATE)
    private var level = Level.entries.getOrElse(prefs.getInt("wordsearch_level", 0)) { Level.EASY }
    private var puzzle = WordSearch.make(level, Random.Default, nextTheme())
    /** Words found so far, in the order they were found (which picks their colour). */
    private val found = ArrayList<PlacedWord>()
    private val stopwatch = Stopwatch()
    private var resumed = false
    private var newBest = false

    private var dragging = false
    private var startRow = 0
    private var startColumn = 0
    private var endRow = 0
    private var endColumn = 0

    private val grid = RectF()
    private val panel = RectF()
    private val list = RectF()
    private var cell = 0f
    private var listColumns = 3

    private val fill = Paint(Paint.ANTI_ALIAS_FLAG)
    private val marker = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.STROKE
        strokeCap = Paint.Cap.ROUND
    }
    private val text = Paint(Paint.ANTI_ALIAS_FLAG).apply { typeface = Typeface.DEFAULT_BOLD }
    private val letterText = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        typeface = Typeface.DEFAULT_BOLD
        textAlign = Paint.Align.CENTER
    }
    private val wordText = Paint(Paint.ANTI_ALIAS_FLAG).apply { textAlign = Paint.Align.CENTER }

    private val levelButton = PillButton("")
    private val newGameButton = PillButton(context.getString(CommonR.string.new_game))
    private val buttons = listOf(levelButton, newGameButton)
    private val tracker = ButtonTracker { buttons }

    private val markerColours = intArrayOf(
        Palette.BLUE, Palette.GOOD, Palette.PINK, Palette.ACCENT, Palette.PURPLE, Palette.TEAL, Palette.LIME, Palette.BAD,
    )

    private val tick = object : Runnable {
        override fun run() {
            invalidate()
            if (stopwatch.running) postDelayed(this, 1_000)
        }
    }

    init {
        contentDescription = context.getString(R.string.app_name)
    }

    private val isComplete: Boolean
        get() = found.size == puzzle.words.size

    private fun best() = BestScore(context, "wordsearch_" + level.name.lowercase(), lowerIsBetter = true)

    override fun onLayoutGame() {
        val margin = dp(16f)
        val gap = dp(12f)
        val buttonHeight = dp(52f)
        val rowHeight = sp(26f)
        val footerTop = safe.bottom - margin - buttonHeight
        if (safe.width() > safe.height() * 1.2f) {
            val size = min(safe.height() - 2 * margin, safe.width() * 0.55f)
            grid.set(safe.left + margin, safe.centerY() - size / 2f, safe.left + margin + size, safe.centerY() + size / 2f)
            panel.set(grid.right, safe.top, safe.right, safe.bottom)
            listColumns = 2
            val listHeight = ceil(puzzle.words.size / listColumns.toFloat()) * rowHeight
            val listTop = panel.top + headerHeight + ((footerTop - gap - panel.top - headerHeight - listHeight) / 2f).coerceAtLeast(0f)
            list.set(panel.left + margin, listTop, panel.right - margin, listTop + listHeight)
        } else {
            panel.set(safe)
            listColumns = 3
            val listHeight = ceil(puzzle.words.size / listColumns.toFloat()) * rowHeight
            val listTop = footerTop - gap - listHeight
            val top = safe.top + headerHeight
            val bottom = listTop - gap
            val size = min(safe.width() - 2 * margin, bottom - top)
            val gridTop = top + (bottom - top - size) / 2f
            grid.set(safe.centerX() - size / 2f, gridTop, safe.centerX() + size / 2f, gridTop + size)
            list.set(safe.left + margin, listTop, safe.right - margin, listTop + listHeight)
        }
        layoutButtonRow(buttons, panel.left, panel.right, footerTop, buttonHeight)
        cell = grid.width() / puzzle.size
    }

    override fun onDraw(canvas: Canvas) {
        canvas.drawColor(Palette.BACKGROUND)
        val bestValue = best().value
        val stats = context.getString(R.string.theme, Themes.number(puzzle.theme), puzzle.theme) + "     " +
            context.getString(CommonR.string.time, formatTime(stopwatch.seconds)) + "     " +
            (if (bestValue == null) context.getString(CommonR.string.best_time_none) else context.getString(CommonR.string.best_time, formatTime(bestValue)))
        val (status, colour) = when {
            isComplete -> {
                var message = context.getString(R.string.all_found, formatTime(stopwatch.seconds))
                if (newBest) message += "  " + context.getString(CommonR.string.new_best)
                message to Palette.GOOD
            }
            found.isEmpty() -> context.getString(R.string.hint) to Palette.MUTED
            else -> context.getString(R.string.found, found.size, puzzle.words.size) to Palette.TEXT
        }
        drawHeader(canvas, text, panel.left, panel.right, panel.top, context.getString(R.string.app_name), stats, status, colour)
        drawGrid(canvas)
        drawWordList(canvas)
        levelButton.label = context.getString(if (level == Level.EASY) CommonR.string.easy else CommonR.string.hard)
        text.textSize = sp(16f)
        for (button in buttons) button.draw(canvas, fill, text)
    }

    private fun cellX(column: Int) = grid.left + (column + 0.5f) * cell
    private fun cellY(row: Int) = grid.top + (row + 0.5f) * cell

    private fun drawGrid(canvas: Canvas) {
        fill.color = Palette.BOARD
        val corner = dp(10f)
        canvas.drawRoundRect(grid, corner, corner, fill)
        marker.strokeWidth = cell * 0.78f
        for ((i, word) in found.withIndex()) {
            marker.color = markerColours[i % markerColours.size]
            marker.alpha = 120
            canvas.drawLine(cellX(word.column), cellY(word.row), cellX(word.endColumn), cellY(word.endRow), marker)
        }
        if (dragging) {
            marker.color = Palette.ACCENT
            marker.alpha = 170
            canvas.drawLine(cellX(startColumn), cellY(startRow), cellX(endColumn), cellY(endRow), marker)
        }
        marker.alpha = 255
        letterText.textSize = cell * 0.58f
        letterText.color = Palette.TEXT
        val baseline = -(letterText.descent() + letterText.ascent()) / 2f
        for (row in 0 until puzzle.size) {
            for (column in 0 until puzzle.size) {
                canvas.drawText(puzzle[row, column].toString(), cellX(column), cellY(row) + baseline, letterText)
            }
        }
    }

    private fun drawWordList(canvas: Canvas) {
        val rowHeight = list.height() / ceil(puzzle.words.size / listColumns.toFloat())
        val columnWidth = list.width() / listColumns
        wordText.textSize = min(sp(17f), rowHeight * 0.7f)
        for ((i, word) in puzzle.words.withIndex()) {
            val x = list.left + (i % listColumns + 0.5f) * columnWidth
            val y = list.top + (i / listColumns + 0.5f) * rowHeight - (wordText.descent() + wordText.ascent()) / 2f
            val isFound = word in found
            wordText.color = if (isFound) Palette.MUTED else Palette.TEXT
            wordText.isStrikeThruText = isFound
            canvas.drawText(word.word, x, y, wordText)
        }
        wordText.isStrikeThruText = false
    }

    override fun onTouchEvent(event: MotionEvent): Boolean {
        val x = event.x
        val y = event.y
        when (event.actionMasked) {
            MotionEvent.ACTION_DOWN -> {
                if (!tracker.down(x, y) && grid.contains(x, y) && !isComplete) {
                    dragging = true
                    startRow = ((y - grid.top) / cell).toInt().coerceIn(0, puzzle.size - 1)
                    startColumn = ((x - grid.left) / cell).toInt().coerceIn(0, puzzle.size - 1)
                    endRow = startRow
                    endColumn = startColumn
                }
                invalidate()
            }
            MotionEvent.ACTION_MOVE -> if (dragging) {
                val (row, column) = WordSearch.snap(puzzle.size, startRow, startColumn, (y - grid.top) / cell, (x - grid.left) / cell)
                if (row != endRow || column != endColumn) {
                    endRow = row
                    endColumn = column
                    invalidate()
                }
            }
            MotionEvent.ACTION_UP -> {
                if (dragging) {
                    dragging = false
                    checkSelection()
                } else {
                    when (tracker.up(x, y)) {
                        levelButton -> {
                            level = if (level == Level.EASY) Level.HARD else Level.EASY
                            prefs.edit().putInt("wordsearch_level", level.ordinal).apply()
                            newGame()
                        }
                        newGameButton -> newGame()
                        else -> Unit
                    }
                }
                performClick()
                invalidate()
            }
            MotionEvent.ACTION_CANCEL -> {
                dragging = false
                tracker.cancel()
                invalidate()
            }
        }
        return true
    }

    override fun performClick(): Boolean = super.performClick()

    private fun checkSelection() {
        val word = puzzle.wordBetween(startRow, startColumn, endRow, endColumn) ?: return
        if (word in found) return
        found.add(word)
        performHapticFeedback(HapticFeedbackConstants.KEYBOARD_TAP)
        if (isComplete) {
            stopwatch.pause()
            removeCallbacks(tick)
            newBest = best().submit(stopwatch.seconds)
        }
    }

    private fun newGame() {
        puzzle = WordSearch.make(level, Random.Default, nextTheme())
        found.clear()
        newBest = false
        dragging = false
        stopwatch.reset()
        removeCallbacks(tick)
        onLayoutGame()
        if (resumed) startClock()
    }

    /** Works through every theme in a random order before any comes round again. */
    private fun nextTheme(): Theme {
        var played = prefs.getStringSet("wordsearch_played", null).orEmpty()
        if (Themes.all.all { it.name in played }) played = emptySet()
        val theme = Themes.next(played, Random.Default)
        prefs.edit().putStringSet("wordsearch_played", played + theme.name).apply()
        return theme
    }

    private fun startClock() {
        if (isComplete) return
        stopwatch.start()
        removeCallbacks(tick)
        post(tick)
    }

    fun pause() {
        resumed = false
        stopwatch.pause()
        removeCallbacks(tick)
    }

    fun resume() {
        resumed = true
        startClock()
    }

    override fun onDetachedFromWindow() {
        removeCallbacks(tick)
        super.onDetachedFromWindow()
    }
}
