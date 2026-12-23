package io.github.ramzafftdk.games.sudoku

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
import java.util.concurrent.Executors
import kotlin.math.min
import kotlin.random.Random
import io.github.ramzafftdk.games.common.R as CommonR

class SudokuView(context: Context) : GameView(context) {
    private val prefs = context.getSharedPreferences("settings", Context.MODE_PRIVATE)
    private var difficulty = Difficulty.entries.getOrElse(prefs.getInt("sudoku_difficulty", 0)) { Difficulty.EASY }

    /** Null while a new puzzle is being made. */
    private var game: SudokuGame? = null
    private val worker = Executors.newSingleThreadExecutor { Thread(it, "sudoku-maker").apply { isDaemon = true } }
    private var generation = 0
    private var selected = -1
    private var notesMode = false
    private val stopwatch = Stopwatch()
    private var resumed = false
    private var newBest = false

    private val grid = RectF()
    private val panel = RectF()
    private var cell = 0f

    private val fill = Paint(Paint.ANTI_ALIAS_FLAG)
    private val line = Paint(Paint.ANTI_ALIAS_FLAG).apply { strokeCap = Paint.Cap.SQUARE }
    private val text = Paint(Paint.ANTI_ALIAS_FLAG).apply { typeface = Typeface.DEFAULT_BOLD }
    private val digitText = Paint(Paint.ANTI_ALIAS_FLAG).apply { textAlign = Paint.Align.CENTER }

    private val digitButtons = List(9) { PillButton((it + 1).toString()) }
    private val notesButton = PillButton(context.getString(R.string.notes))
    private val eraseButton = PillButton(context.getString(R.string.erase))
    private val undoButton = PillButton(context.getString(CommonR.string.undo))
    private val difficultyButton = PillButton("")
    private val newGameButton = PillButton(context.getString(CommonR.string.new_game))
    private val toolButtons = listOf(notesButton, eraseButton, undoButton)
    private val footerButtons = listOf(difficultyButton, newGameButton)
    private val allButtons = digitButtons + toolButtons + footerButtons
    private val tracker = ButtonTracker { allButtons }

    private val tick = object : Runnable {
        override fun run() {
            invalidate()
            if (stopwatch.running) postDelayed(this, 1_000)
        }
    }

    init {
        contentDescription = context.getString(R.string.app_name)
        newGame()
    }

    private fun best() = BestScore(context, "sudoku_" + difficulty.name.lowercase(), lowerIsBetter = true)

    private fun difficultyName() = context.getString(
        when (difficulty) {
            Difficulty.EASY -> CommonR.string.easy
            Difficulty.MEDIUM -> CommonR.string.medium
            Difficulty.HARD -> CommonR.string.hard
        },
    )

    override fun onLayoutGame() {
        val margin = dp(16f)
        val gap = dp(10f)
        val buttonHeight = dp(50f)
        val digitHeight = dp(50f)
        val footerTop = safe.bottom - margin - buttonHeight
        if (safe.width() > safe.height() * 1.2f) {
            val size = min(safe.height() - 2 * margin, safe.width() * 0.55f)
            grid.set(safe.left + margin, safe.centerY() - size / 2f, safe.left + margin + size, safe.centerY() + size / 2f)
            panel.set(grid.right, safe.top, safe.right, safe.bottom)
            val toolTop = footerTop - gap - buttonHeight
            val rowHeight = dp(46f)
            val digitsTop = toolTop - gap - rowHeight * 2 - dp(8f)
            layoutDigits(digitButtons.subList(0, 5), digitsTop, rowHeight)
            layoutDigits(digitButtons.subList(5, 9), digitsTop + rowHeight + dp(8f), rowHeight)
            layoutButtonRow(toolButtons, panel.left, panel.right, toolTop, buttonHeight)
        } else {
            panel.set(safe)
            val toolTop = footerTop - gap - buttonHeight
            val digitsTop = toolTop - gap - digitHeight
            val top = safe.top + headerHeight
            val bottom = digitsTop - gap
            val size = min(safe.width() - 2 * margin, bottom - top)
            val gridTop = top + (bottom - top - size) / 2f
            grid.set(safe.centerX() - size / 2f, gridTop, safe.centerX() + size / 2f, gridTop + size)
            layoutDigits(digitButtons, digitsTop, digitHeight)
            layoutButtonRow(toolButtons, panel.left, panel.right, toolTop, buttonHeight)
        }
        layoutButtonRow(footerButtons, panel.left, panel.right, footerTop, buttonHeight)
        cell = grid.width() / 9f
    }

    private fun layoutDigits(buttons: List<PillButton>, top: Float, height: Float) {
        val gap = dp(6f)
        val room = panel.width() - dp(24f)
        val width = min(dp(60f), (room - gap * (buttons.size - 1)) / buttons.size)
        var left = panel.centerX() - (width * buttons.size + gap * (buttons.size - 1)) / 2f
        for (button in buttons) {
            button.rect.set(left, top, left + width, top + height)
            left += width + gap
        }
    }

    override fun onDraw(canvas: Canvas) {
        canvas.drawColor(Palette.BACKGROUND)
        val current = game
        val bestValue = best().value
        val stats = difficultyName() + "     " +
            context.getString(CommonR.string.time, formatTime(stopwatch.seconds)) + "     " +
            (if (bestValue == null) context.getString(CommonR.string.best_time_none) else context.getString(CommonR.string.best_time, formatTime(bestValue)))
        val (status, colour) = when {
            current == null -> context.getString(R.string.making) to Palette.MUTED
            current.isSolved -> {
                var message = context.getString(R.string.solved, formatTime(stopwatch.seconds))
                if (newBest) message += "  " + context.getString(CommonR.string.new_best)
                message to Palette.GOOD
            }
            selected >= 0 && current.clashes(selected) -> context.getString(R.string.clash) to Palette.BAD
            notesMode -> context.getString(R.string.notes_hint) to Palette.ACCENT
            else -> context.getString(R.string.hint) to Palette.MUTED
        }
        drawHeader(canvas, text, panel.left, panel.right, panel.top, context.getString(R.string.app_name), stats, status, colour)
        drawGrid(canvas, current)

        notesButton.selected = notesMode
        val playing = current != null && !current.isSolved
        for (digit in 1..9) digitButtons[digit - 1].enabled = playing && current!!.placed(digit) < 9
        notesButton.enabled = playing
        eraseButton.enabled = playing && selected >= 0 && !current!!.isGiven(selected)
        undoButton.enabled = playing && current!!.canUndo
        difficultyButton.label = difficultyName()
        text.textSize = sp(20f)
        for (button in digitButtons) button.draw(canvas, fill, text)
        text.textSize = sp(16f)
        for (button in toolButtons + footerButtons) button.draw(canvas, fill, text)
    }

    private fun drawGrid(canvas: Canvas, current: SudokuGame?) {
        fill.color = Palette.BOARD
        canvas.drawRect(grid, fill)
        if (current != null) {
            val selectedDigit = if (selected >= 0) current.values[selected] else 0
            for (i in 0 until 81) {
                val left = grid.left + Cells.column(i) * cell
                val top = grid.top + Cells.row(i) * cell
                val highlight = when {
                    current.isSolved -> Palette.GOOD to 50
                    i == selected -> Palette.ACCENT to 120
                    selectedDigit != 0 && current.values[i] == selectedDigit -> Palette.BLUE to 80
                    selected >= 0 && i in Cells.peers[selected] -> Palette.SURFACE to 255
                    else -> null
                }
                if (highlight != null) {
                    fill.color = highlight.first
                    fill.alpha = highlight.second
                    canvas.drawRect(left, top, left + cell, top + cell, fill)
                    fill.alpha = 255
                }
                val digit = current.values[i]
                if (digit != 0) {
                    digitText.textSize = cell * 0.62f
                    digitText.typeface = if (current.isGiven(i)) Typeface.DEFAULT_BOLD else Typeface.DEFAULT
                    digitText.color = when {
                        current.clashes(i) && !current.isGiven(i) -> Palette.BAD
                        current.isGiven(i) -> Palette.TEXT
                        else -> Palette.BLUE
                    }
                    canvas.drawText(digit.toString(), left + cell / 2f, top + cell / 2f - (digitText.descent() + digitText.ascent()) / 2f, digitText)
                } else if (current.notes[i] != 0) {
                    digitText.textSize = cell * 0.27f
                    digitText.typeface = Typeface.DEFAULT
                    digitText.color = Palette.MUTED
                    for (note in 1..9) {
                        if (current.notes[i] and (1 shl note) == 0) continue
                        val nx = left + ((note - 1) % 3 + 0.5f) * cell / 3f
                        val ny = top + ((note - 1) / 3 + 0.5f) * cell / 3f
                        canvas.drawText(note.toString(), nx, ny - (digitText.descent() + digitText.ascent()) / 2f, digitText)
                    }
                }
            }
        }
        for (k in 0..9) {
            val thick = k % 3 == 0
            line.color = if (thick) Palette.MUTED else Palette.SURFACE_PRESSED
            line.strokeWidth = if (thick) dp(2.5f) else dp(1f)
            val offset = k * cell
            canvas.drawLine(grid.left + offset, grid.top, grid.left + offset, grid.bottom, line)
            canvas.drawLine(grid.left, grid.top + offset, grid.right, grid.top + offset, line)
        }
    }

    override fun onTouchEvent(event: MotionEvent): Boolean {
        val x = event.x
        val y = event.y
        when (event.actionMasked) {
            MotionEvent.ACTION_DOWN -> {
                if (!tracker.down(x, y) && grid.contains(x, y) && game != null) {
                    val tapped = ((y - grid.top) / cell).toInt().coerceIn(0, 8) * 9 + ((x - grid.left) / cell).toInt().coerceIn(0, 8)
                    selected = if (tapped == selected) -1 else tapped
                }
                invalidate()
            }
            MotionEvent.ACTION_UP -> {
                val button = tracker.up(x, y)
                if (button != null) pressed(button)
                performClick()
                invalidate()
            }
            MotionEvent.ACTION_CANCEL -> {
                tracker.cancel()
                invalidate()
            }
        }
        return true
    }

    override fun performClick(): Boolean = super.performClick()

    private fun pressed(button: PillButton) {
        val current = game
        when (button) {
            newGameButton -> newGame()
            difficultyButton -> {
                difficulty = Difficulty.entries[(difficulty.ordinal + 1) % Difficulty.entries.size]
                prefs.edit().putInt("sudoku_difficulty", difficulty.ordinal).apply()
                newGame()
            }
            notesButton -> notesMode = !notesMode
            eraseButton -> if (current != null && selected >= 0) current.erase(selected)
            undoButton -> current?.undo()
            else -> {
                val digit = digitButtons.indexOf(button) + 1
                if (digit < 1 || current == null || selected < 0) return
                if (notesMode) {
                    current.toggleNote(selected, digit)
                } else if (!current.place(selected, digit)) {
                    // Tapping the number already there takes it out again.
                    if (current.values[selected] == digit) current.erase(selected)
                } else if (current.isSolved) {
                    solved()
                }
            }
        }
    }

    private fun solved() {
        stopwatch.pause()
        removeCallbacks(tick)
        newBest = best().submit(stopwatch.seconds)
        selected = -1
        performHapticFeedback(HapticFeedbackConstants.LONG_PRESS)
    }

    private fun newGame() {
        val token = ++generation
        game = null
        selected = -1
        notesMode = false
        newBest = false
        stopwatch.reset()
        removeCallbacks(tick)
        val level = difficulty
        worker.execute {
            val puzzle = PuzzleMaker.make(level, Random.Default)
            post {
                if (token == generation) {
                    game = SudokuGame(puzzle)
                    if (resumed) startClock()
                    invalidate()
                }
            }
        }
    }

    private fun startClock() {
        val current = game ?: return
        if (current.isSolved) return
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
        generation++
        removeCallbacks(tick)
        worker.shutdownNow()
        super.onDetachedFromWindow()
    }
}
