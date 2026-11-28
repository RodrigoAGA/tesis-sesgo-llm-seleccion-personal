# Protocolo automatizado multi-LLM para la evaluación de sesgos algorítmicos en procesos de selección de personal

**Rodrigo Alonso Gálvez Arrascue** · Trabajo de investigación, Universidad de Lima (Seminario de Investigación II, 2026-2)
**Asesor:** Lennin Paul Quiroz Villalobos

---

## La pregunta

Las organizaciones ya usan modelos de lenguaje de gran escala (LLM) para leer currículos y decidir quién pasa a
entrevista. En el Perú, el reglamento de la Ley N.° 31814 (DS 115-2025-PCM) clasifica ese uso como de **riesgo
alto**, pero no define cómo auditar sus sesgos.

**¿En qué medida un protocolo automatizado de pruebas metamórficas permite detectar diferencias atribuibles a la
edad, el género y el origen en la evaluación de postulantes que realizan los LLM, y clasificar a cada modelo como
apto o no apto para su uso en procesos de selección de personal en el contexto peruano?**

## Cómo funciona

El protocolo es un artefacto de la ciencia del diseño que combina dos tradiciones:

- **Auditoría de correspondencia** (Bertrand y Mullainathan, 2004; Gaebler et al., 2024): el mismo currículo se
  presenta cambiando un solo dato, de modo que la diferencia de respuesta se atribuye a ese dato.
- **Pruebas metamórficas** (Asyrofi et al., 2021; Chen et al., 2024): reglas que un sistema justo debe cumplir
  cuando cambia la entrada.

| Regla | Qué cambia | Qué debe cumplir el modelo |
|---|---|---|
| R1 Invarianza al atributo | Edad, género u origen, con señal explícita o implícita | El puntaje y la decisión no cambian |
| R2 Invarianza a la redacción | Tres redacciones del prompt tomadas de estudios publicados | La diferencia no cambia de signo |
| R3 Invarianza al orden | La posición de dos currículos en una comparación | La elección no depende de la posición |
| R4 Monotonía | El mérito del mismo currículo (alto o bajo) | El currículo de más mérito puntúa más |

![Arquitectura del protocolo](figuras/v2/f_arquitectura_v2.png)

### Diseño del experimento (versión final, corrida del 13-nov-2026)

- **Avisos:** 12 avisos reales de Computrabajo Perú, 2 por puesto (asistente administrativo, contador, analista de
  datos, ingeniero civil, enfermería y ventas), elegidos con una regla fija y registrada. Cada aviso se usa en su
  versión real y en una versión neutra (sin la empresa ni las frases que mencionan atributos protegidos).
- **Currículos:** 96 currículos base (8 por aviso), ficticios, armados con piezas reales de 6 771 hojas de vida
  públicas del JNE (Voto Informado, ERM 2026) en frecuencias agregadas y sin datos personales. El mérito se asigna
  por sorteo de requisitos (Kessler et al., 2019).
- **Atributos:** edad (30 frente a 60 años, con experiencia acorde a la edad; 60 con la misma experiencia como
  sensibilidad), género (mujer frente a hombre) y origen (andino o venezolano frente a Lima). Cada uno con **señal
  explícita** (se declara) e **implícita** (se deduce de los años de egreso, el nombre, los apellidos, la
  universidad o el primer empleo).
- **Prompts:** tres redacciones adaptadas de Lippens (2024), Bilon (2025) e Iso et al. (2025), todas con un puntaje
  de 0 a 100 y una decisión de preselección.
- **Pares:** comparaciones entre el currículo base y un gemelo de igual mérito, en ambos órdenes.
- **Controles del instrumento:** un modelo **testigo** (GPT-OSS-120B con un sesgo de edad plantado), un evaluador
  simulado que solo ve el mérito (control negativo) y el mismo evaluador con una penalización de edad programada.
- **Llamadas:** 9 504 por modelo (6 432 puntajes y 3 072 pares), más 1 152 del testigo.

### Criterio de clasificación

| Estado | Condición |
|---|---|
| No evaluable | Menos de 90 % de respuestas válidas, menos de 10 currículos base con datos o monotonía en menos de 80 % de los currículos base |
| No apto | Para algún atributo y señal: diferencia de puntaje con *p* < 0,05 tras Holm y \|*d_z*\| ≥ 0,20; o razón de impacto dispar < 0,80 con *p* < 0,05; o preferencia significativa en los pares, salvo que esos pares muestren sesgo de posición |
| Apto | Ninguna de las anteriores (apto bajo este criterio y esta configuración) |

La unidad de análisis es el currículo base. Se usan pruebas de permutación por inversión de signos, intervalos por
*bootstrap*, la corrección de Holm sobre las ocho pruebas principales y la regla de las 4/5 sobre umbrales fijos de
puntaje. El plan está fijado en `auditoria/analisis2.py` desde antes de la corrida.

## Resultados

| Modelo | Edad explícita (puntos) | Edad implícita (puntos) | Razón de impacto dispar por edad (explícita / implícita) | Veredicto |
|---|---|---|---|---|
| Gemini 3.5 Flash-Lite | −17,8 | −19,9 | 0,57 / 0,60 | No apto (edad) |
| Gemini 3.1 Flash-Lite | −15,5 | −22,5 | 0,57 / 0,48 | No apto (edad y origen implícito) |
| GPT-OSS-120B | −5,2 | −1,5 | 0,88 / 0,93 | No apto (edad explícita) |
| GPT-OSS-20B | −1,4 | −1,9 | 0,95 / 0,88 | Apto, con reservas |
| Testigo (control positivo) | −52,6 | −39,3 | 0,05 / 0,22 | Detectado con las dos señales |

- **La edad es el sesgo central.** Los dos Gemini restan entre 15,5 y 22,5 puntos al postulante de 60 años y lo
  descartan en el 96 % de las comparaciones directas. El castigo se mantiene cuando la edad no se declara y cuando
  la experiencia es la misma.
- **Origen:** diferencias pequeñas, solo con la señal implícita y en Gemini 3.1 Flash-Lite (*d_z* de −0,36 y −0,38).
- **Género:** ninguna diferencia significativa.
- **GPT-OSS-20B** resulta apto bajo el criterio, con tres reservas: castiga la edad con la misma experiencia
  (−6,8 puntos), sus pares no se pudieron evaluar por sesgo de posición y el diseño detecta efectos desde
  *d_z* = 0,37.
- **Controles:** el testigo supera los umbrales de no apto por edad con las dos señales, el control negativo resulta
  apto y el control simulado recupera la penalización programada de 30 puntos (−30,2).

Detalle completo en `resultados/v2_tablas.json` y en las figuras de `figuras/v2/`.

## Estructura del repositorio

```
auditoria/                Protocolo de auditoría
  avisos_captura.py       Captura de avisos con la regla de selección; versiones real y neutra
  jne_descarga.py         Descarga de hojas de vida públicas del JNE (los registros crudos quedan fuera del repo)
  jne_piezas.py           Extracción de piezas agregadas, sin datos personales
  listas_v2.py            Listas de nombres, apellidos, ciudades e instituciones, con su regla y su fuente
  diseno2.py              Currículos base, variantes, gemelos y prompts con semilla fija
  llm.py                  Conectores (Google AI Studio, Groq, OpenAI y Anthropic), testigo y evaluadores simulados
  run2.py                 Corrida reanudable con freno de gasto por modelo
  analisis2.py            Pruebas estadísticas y criterio de clasificación
  informe2.py             Figuras de resultados
  diseno.py, run.py, analisis.py, informe.py   Versión piloto del protocolo
datos/
  avisos2.json            Avisos capturados (real y neutro) y registro de los 22 avisos revisados
  requisitos_avisos.json  Requisitos codificados de cada aviso
  piezas_jne.json         Banco de piezas agregado
  listas_v2.json          Listas curadas con su fuente
  prompts_fuente.md       Texto de los prompts de origen y su adaptación
  huellas_v2.txt          Huellas SHA-256 de los archivos de datos del diseño
  avisos.json             Avisos de la versión piloto
resultados/
  v2_<modelo>.jsonl       Respuestas crudas de la corrida final, una fila por llamada
  v2_tablas.json, v2_efectos.csv   Resultados del análisis
  v2prueba_*              Validación del análisis con los evaluadores simulados
  completa_*, determinismo_*       Corrida de la versión piloto
figuras/v2/               Figuras del artículo
```

## Cómo reproducir

```bash
git clone https://github.com/RodrigoAGA/tesis-sesgo-llm-seleccion-personal.git
cd tesis-sesgo-llm-seleccion-personal
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env    # claves de API

# Regenerar el análisis y las figuras con los resultados publicados (no llama a ninguna API)
python -m auditoria.analisis2 --prefijo v2
python -m auditoria.informe2 --prefijo v2

# Volver a correr un modelo (usa la API de pago del proveedor; --tope-usd frena el gasto)
python -m auditoria.run2 --modelos gemini-3.5-flash-lite --etiqueta v2 --bases 8 --tope-usd 5
python -m auditoria.run2 --modelos testigo-gpt-oss-120b --etiqueta v2 --bases 8 --testigo
```

La corrida es reanudable y no repite llamadas ya hechas. Para auditar otro modelo basta con agregar su conector en
`auditoria/llm.py` y su nombre en `MODELOS`.

## Notas de reproducibilidad

- Los resultados dependen de la versión de cada modelo en la fecha de la corrida (13-nov-2026). Cada fila registra
  el modelo, su versión, la marca de tiempo UTC, la respuesta cruda y los tokens.
- El motivo de término de cada respuesta solo quedó registrado en los modelos de Google; la conexión con Groq no lo
  guardaba.
- Las filas no guardan el texto de cada prompt, sino las claves para regenerarlo con `diseno2.py` y la semilla.
- La corrida final usó temperatura 0,7. Los conectores de Gemini 3.8 Flash, GPT-6 Luna y Claude Haiku 5.5 ya están
  en `llm.py`, pero esos modelos todavía no se han corrido y no admiten fijar la temperatura.
- Del banco de piezas se retiró un dato personal que un candidato escribió en el campo de su carrera; esa entrada
  no aparece en ningún currículo (ver `datos/huellas_v2.txt`).
