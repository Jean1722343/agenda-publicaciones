package app.agenda.celular

import android.content.Context
import android.content.res.ColorStateList
import android.graphics.Bitmap
import android.graphics.Color
import android.graphics.Matrix
import android.graphics.Outline
import android.graphics.Typeface
import android.graphics.drawable.Drawable
import android.graphics.drawable.GradientDrawable
import android.graphics.drawable.RippleDrawable
import android.text.TextUtils
import android.view.Gravity
import android.view.View
import android.view.ViewGroup.LayoutParams.MATCH_PARENT
import android.view.ViewGroup.LayoutParams.WRAP_CONTENT
import android.view.ViewOutlineProvider
import android.view.accessibility.AccessibilityNodeInfo
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.TextView

/** Las piezas con las que se arma la pantalla: medidas, letras, botones y el círculo de cada cuenta. */

fun Context.dp(n: Int) = (n * resources.displayMetrics.density).toInt()
fun Context.columna() = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
fun Context.fila() = LinearLayout(this).apply { gravity = Gravity.CENTER_VERTICAL }
fun Context.ancho(arriba: Int = 0, abajo: Int = 0) =
    LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT).apply { topMargin = dp(arriba); bottomMargin = dp(abajo) }
fun reparte() = LinearLayout.LayoutParams(0, WRAP_CONTENT, 1f)

fun Context.letra(texto: CharSequence, tamano: Float, fuerte: Boolean = false, color: Int = R.color.tinta, renglones: Int = 0) = TextView(this).apply {
    text = texto
    textSize = tamano
    setTextColor(getColor(color))
    setLineSpacing(0f, 1.1f)
    if (fuerte) typeface = Typeface.create("sans-serif-medium", Typeface.NORMAL)
    if (renglones > 0) { maxLines = renglones; ellipsize = TextUtils.TruncateAt.END }
}

fun Context.caja(color: Int, radio: Int, borde: Int? = null) = GradientDrawable().apply {
    setColor(getColor(color))
    cornerRadius = dp(radio).toFloat()
    if (borde != null) setStroke(dp(1), getColor(borde))
}

fun Context.alTocar(fondo: Drawable?, radio: Int) = RippleDrawable(ColorStateList.valueOf(0x33888888), fondo, caja(R.color.accion, radio))

fun View.redondear(radio: Int) {
    outlineProvider = object : ViewOutlineProvider() {
        override fun getOutline(v: View, o: Outline) = o.setRoundRect(0, 0, v.width, v.height, v.context.dp(radio).toFloat())
    }
    clipToOutline = true
}

/** Para que TalkBack lo anuncie como botón. */
fun View.comoBoton() = apply {
    isClickable = true
    isFocusable = true
    accessibilityDelegate = object : View.AccessibilityDelegate() {
        override fun onInitializeAccessibilityNodeInfo(v: View, i: AccessibilityNodeInfo) {
            super.onInitializeAccessibilityNodeInfo(v, i)
            i.className = "android.widget.Button"
        }
    }
}

/** Llena el ancho y recorta por abajo: el título de un video va arriba. */
class Portada(contexto: Context) : ImageView(contexto) {
    init { scaleType = ScaleType.MATRIX }

    override fun setFrame(l: Int, t: Int, r: Int, b: Int): Boolean {
        val cambio = super.setFrame(l, t, r, b)
        acomodar()
        return cambio
    }

    override fun setImageBitmap(b: Bitmap?) {
        super.setImageBitmap(b)
        acomodar()
    }

    private fun acomodar() {
        val d = drawable ?: return
        if (width == 0 || d.intrinsicWidth <= 0) return
        val escala = maxOf(width / d.intrinsicWidth.toFloat(), height / d.intrinsicHeight.toFloat())
        val sobra = height - d.intrinsicHeight * escala
        imageMatrix = Matrix().apply { setScale(escala, escala); postTranslate((width - d.intrinsicWidth * escala) / 2, sobra * .08f) }
    }
}

enum class Tono { FUERTE, SUAVE, SOLO }

fun Context.boton(texto: String, tono: Tono = Tono.SOLO, icono: Int? = null, toque: () -> Unit): View = fila().apply {
    val tinta = if (tono == Tono.FUERTE) android.R.color.white else if (tono == Tono.SUAVE) R.color.tinta else R.color.enlace
    gravity = Gravity.CENTER
    minimumHeight = dp(if (tono == Tono.FUERTE) 56 else 48)
    setPadding(dp(14), dp(6), dp(14), dp(6))
    background = alTocar(when (tono) { Tono.FUERTE -> caja(R.color.accion, 16); Tono.SUAVE -> caja(R.color.boton, 14); Tono.SOLO -> null }, if (tono == Tono.FUERTE) 16 else 14)
    if (icono != null) addView(dibujo(icono, tinta), LinearLayout.LayoutParams(dp(20), dp(20)).apply { marginEnd = dp(8) })
    addView(letra(texto, if (tono == Tono.FUERTE) 17f else 15f, true, tinta, renglones = if (tono == Tono.FUERTE) 1 else 2).apply { gravity = Gravity.CENTER })
    contentDescription = texto
    comoBoton()
    setOnClickListener { toque() }
}

fun Context.dibujo(icono: Int, color: Int) = ImageView(this).apply {
    setImageResource(icono)
    imageTintList = ColorStateList.valueOf(getColor(color))
}

/** El color que se le puso a la cuenta en el panel. */
fun Context.tono(color: String) = runCatching { Color.parseColor(color) }.getOrDefault(getColor(R.color.suave))

/** La cuenta en un círculo de su color, con sus iniciales. `anillo` la marca como la elegida. */
fun Context.circulo(nombre: String, color: Int, medida: Int, anillo: Boolean = false) = letra(iniciales(nombre), medida * .36f, true).apply {
    gravity = Gravity.CENTER
    includeFontPadding = false
    setTextColor(if (Color.luminance(color) > .36f) 0xFF171B22.toInt() else Color.WHITE)
    setTextSize(android.util.TypedValue.COMPLEX_UNIT_PX, dp(medida) * .36f)  // la inicial no crece fuera del círculo
    val lleno = GradientDrawable().apply { shape = GradientDrawable.OVAL; setColor(color) }
    background = if (!anillo) lleno else android.graphics.drawable.LayerDrawable(arrayOf(
        GradientDrawable().apply { shape = GradientDrawable.OVAL; setStroke(dp(2), getColor(R.color.tinta)) }, lleno)).apply { setLayerInset(1, dp(4), dp(4), dp(4), dp(4)) }
    layoutParams = LinearLayout.LayoutParams(dp(medida), dp(medida))
    importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO
}

private fun iniciales(nombre: String): String {
    val palabras = nombre.split(' ', '.', '_').filter { it.isNotEmpty() }
    return listOfNotNull(palabras.firstOrNull(), palabras.drop(1).lastOrNull()).joinToString("") { it.take(1) }.uppercase().ifEmpty { "?" }
}
