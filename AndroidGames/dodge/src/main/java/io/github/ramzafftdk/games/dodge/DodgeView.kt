package io.github.ramzafftdk.games.dodge

import android.content.Context
import android.graphics.Canvas
import android.graphics.Paint
import android.graphics.RectF
import android.graphics.Typeface
import android.os.SystemClock
import android.view.HapticFeedbackConstants
import android.view.MotionEvent
import io.github.ramzafftdk.games.common.BestScore
import io.github.ramzafftdk.games.common.GameView
import io.github.ramzafftdk.games.common.Palette
import kotlin.random.Random
import io.github.ramzafftdk.games.common.R as CommonR

class DodgeView(context: Context) : GameView(context) {
    private enum class State { READY, RUNNING, PAUSED, OVER }

    private var state = State.READY
    private var world: DodgeWorld? = null
    private val play = RectF()
    private val best = BestScore(context, "dodge", lowerIsBetter = false)
    private var newBest = false
    private var lastFrame = 0L
    private var overAt = 0L

    private val fill = Paint(Paint.ANTI_ALIAS_FLAG)
    private val text = Paint(Paint.ANTI_ALIAS_FLAG).apply { typeface = Typeface.DEFAULT_BOLD }
    private val shade = Paint().apply { color = 0xB3161A23.toInt() }

    init {
        contentDescription = context.getString(R.string.app_name)
    }

    override fun onLayoutGame() {
        val top = safe.top + sp(22f) + dp(28f)
        val changed = play.width() != safe.width() || play.height() != safe.bottom - top
        play.set(safe.left, top, safe.right, safe.bottom)
        if (changed || world == null) {
            // A new size means a new playing field; start over.
            world = DodgeWorld(play.width(), play.height(), Random.Default)
            state = State.READY
        }
    }

    fun pause() {
        if (state == State.RUNNING) {
            state = State.PAUSED
            invalidate()
        }
    }

    override fun onDraw(canvas: Canvas) {
        val world = world ?: return
        if (state == State.RUNNING) {
            val now = SystemClock.elapsedRealtimeNanos()
            world.step(((now - lastFrame) / 1_000_000_000f).coerceIn(0f, 0.05f))
            lastFrame = now
            if (world.over) {
                state = State.OVER
                overAt = SystemClock.elapsedRealtime()
                newBest = best.submit(world.score)
                performHapticFeedback(HapticFeedbackConstants.LONG_PRESS)
            }
        }

        canvas.drawColor(Palette.BACKGROUND)
        fill.color = Palette.BOARD
        canvas.drawRect(play, fill)

        canvas.save()
        canvas.translate(play.left, play.top)
        val corner = dp(6f)
        fill.color = Palette.BAD
        for (block in world.blocks) {
            canvas.drawRoundRect(block.x, block.y, block.x + block.w, block.y + block.h, corner, corner, fill)
        }
        val half = world.playerSize / 2f
        fill.color = if (state == State.OVER) Palette.MUTED else Palette.ACCENT
        canvas.drawRoundRect(world.playerX - half, world.playerY - half, world.playerX + half, world.playerY + half, corner, corner, fill)
        canvas.restore()

        // Score bar
        val barY = safe.top + dp(14f) + sp(11f)
        text.textSize = sp(20f)
        text.color = Palette.TEXT
        text.textAlign = Paint.Align.LEFT
        val baseline = barY - (text.descent() + text.ascent()) / 2f
        canvas.drawText(context.getString(R.string.score, world.score), safe.left + dp(16f), baseline, text)
        text.color = Palette.MUTED
        text.textAlign = Paint.Align.RIGHT
        val bestValue = best.value
        canvas.drawText(
            if (bestValue == null) context.getString(CommonR.string.best_none) else context.getString(CommonR.string.best, bestValue),
            safe.right - dp(16f), baseline, text,
        )

        when (state) {
            State.READY -> overlay(canvas, context.getString(R.string.app_name), context.getString(R.string.how_to_play), context.getString(R.string.tap_to_start))
            State.PAUSED -> overlay(canvas, context.getString(R.string.paused), null, context.getString(R.string.tap_to_continue))
            State.OVER -> overlay(
                canvas,
                context.getString(R.string.game_over),
                context.getString(R.string.score, world.score) + if (newBest) "  " + context.getString(CommonR.string.new_best) else "",
                context.getString(R.string.tap_to_play_again),
            )
            State.RUNNING -> postInvalidateOnAnimation()
        }
    }

    private fun overlay(canvas: Canvas, title: String, line: String?, action: String) {
        canvas.drawRect(play, shade)
        val cx = play.centerX()
        var y = play.centerY() - sp(40f)
        text.color = Palette.TEXT
        text.textSize = sp(32f)
        canvas.drawCentredText(title, cx, y, text)
        y += sp(44f)
        if (line != null) {
            text.textSize = sp(17f)
            text.color = if (state == State.OVER && newBest) Palette.GOOD else Palette.MUTED
            canvas.drawCentredText(line, cx, y, text)
            y += sp(40f)
        }
        text.textSize = sp(20f)
        text.color = Palette.ACCENT
        canvas.drawCentredText(action, cx, y, text)
    }

    override fun onTouchEvent(event: MotionEvent): Boolean {
        val x = event.x - play.left
        when (event.actionMasked) {
            MotionEvent.ACTION_DOWN -> when (state) {
                State.READY -> start(x)
                State.PAUSED -> resume()
                State.OVER -> if (SystemClock.elapsedRealtime() - overAt > 600) {
                    world = DodgeWorld(play.width(), play.height(), Random.Default)
                    start(x)
                }
                State.RUNNING -> world?.moveTo(x)
            }
            MotionEvent.ACTION_MOVE -> if (state == State.RUNNING) world?.moveTo(x)
            MotionEvent.ACTION_UP -> performClick()
        }
        return true
    }

    override fun performClick(): Boolean = super.performClick()

    private fun start(x: Float) {
        world?.moveTo(x)
        newBest = false
        resume()
    }

    private fun resume() {
        state = State.RUNNING
        lastFrame = SystemClock.elapsedRealtimeNanos()
        invalidate()
    }
}
