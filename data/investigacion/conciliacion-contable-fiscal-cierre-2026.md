# Investigación — Conciliación contable fiscal para el cierre 2026 (SAD MEX)

Tarea: mex-cola2-148 · slug vivo: conciliacion-contable-fiscal · wp_post_id: 4731
Fecha de investigación: 2026-12-01. Textos legales transcritos del PDF de la Cámara de Diputados
(LeyesBiblio) descargado el 2026-12-01. Nada de este archivo sale de blogs ni de despachos.

---

## A. Ley del Impuesto sobre la Renta (texto vigente; última reforma DOF 01-04-2024)

Fuente: Cámara de Diputados, Ley del Impuesto sobre la Renta, https://www.diputados.gob.mx/LeyesBiblio/pdf/LISR.pdf
Consultada 2026-12-01. La reforma publicada el 13-11-2026 entra en vigor el 01-01-2027 (ver bloque G).

### A.1 Tasa y determinación del resultado fiscal — artículo 9

Cita textual: «Las personas morales deberán calcular el impuesto sobre la renta, aplicando al
resultado fiscal obtenido en el ejercicio la tasa del 30%.»

Cita textual (fracción I): «Se obtendrá la utilidad fiscal disminuyendo de la totalidad de los
ingresos acumulables obtenidos en el ejercicio, las deducciones autorizadas por este Título y la
participación de los trabajadores en las utilidades de las empresas pagada en el ejercicio, en los
términos del artículo 123 de la Constitución Política de los Estados Unidos Mexicanos.»

Cita textual (fracción II): «A la utilidad fiscal del ejercicio se le disminuirán, en su caso, las
pérdidas fiscales pendientes de aplicar de ejercicios anteriores.»

Cita textual (plazo de pago): «El impuesto del ejercicio se pagará mediante declaración que
presentarán ante las oficinas autorizadas, dentro de los tres meses siguientes a la fecha en la que
termine el ejercicio fiscal.»

Cita textual (base de la PTU): «Para determinar la renta gravable a que se refiere el inciso e) de
la fracción IX del artículo 123, apartado A de la Constitución Política de los Estados Unidos
Mexicanos, no se disminuirá la participación de los trabajadores en las utilidades de las empresas
pagada en el ejercicio ni las pérdidas fiscales pendientes de aplicar de ejercicios anteriores.»

Datos que el artículo puede afirmar con este respaldo:
- Tasa del ISR de personas morales: 30%.
- El resultado fiscal se arma con ingresos acumulables menos deducciones autorizadas menos PTU pagada.
- La declaración anual se presenta dentro de los tres meses siguientes al cierre → 31 de marzo de 2027
  para el ejercicio 2026 (cálculo declarado en `calculos_realizados`).
- La base de la PTU NO resta la PTU ni las pérdidas fiscales: por eso la PTU se calcula sobre una
  utilidad distinta de la fiscal. Es una diferencia permanente del cierre.

### A.2 Requisitos de las deducciones — artículo 27, fracción III

Cita textual: «Estar amparadas con un comprobante fiscal y que los pagos cuyo monto exceda de
$2,000.00 se efectúen mediante transferencia electrónica de fondos desde cuentas abiertas a nombre
del contribuyente en instituciones que componen el sistema financiero y las entidades que para tal
efecto autorice el Banco de México; cheque nominativo de la cuenta del contribuyente, tarjeta de
crédito, de débito, de servicios, o los denominados monederos electrónicos autorizados por el
Servicio de Administración Tributaria.»

Uso: el papel de trabajo de conciliación debe probar CFDI y forma de pago en cada partida; un gasto
sin CFDI o pagado en efectivo por más de $2,000.00 no es una diferencia temporal: es una partida no
deducible (permanente).

### A.3 Partidas no deducibles que explican la mayoría de los ajustes — artículo 28

Cita textual (fracción VIII): «Las provisiones para la creación o el incremento de reservas
complementarias de activo o de pasivo que se constituyan con cargo a las adquisiciones o gastos del
ejercicio, con excepción de las relacionadas con las gratificaciones a los trabajadores
correspondientes al ejercicio.»

Cita textual (fracción IX): «Las reservas que se creen para indemnizaciones al personal, para pagos
de antigüedad o cualquier otra de naturaleza análoga, con excepción de las que se constituyan en
los términos de esta Ley.»

Cita textual (fracción XXX): «Los pagos que a su vez sean ingresos exentos para el trabajador,
hasta por la cantidad que resulte de aplicar el factor de 0.53 al monto de dichos pagos. El factor a
que se refiere este párrafo será del 0.47 cuando las prestaciones otorgadas por los contribuyentes a
favor de sus trabajadores que a su vez sean ingresos exentos para dichos trabajadores, en el
ejercicio de que se trate, no disminuyan respecto de las otorgadas en el ejercicio fiscal inmediato
anterior.»

Cita textual (fracción VI): «Las sanciones, las indemnizaciones por daños y perjuicios o las penas
convencionales.»

Uso: provisiones contables (incobrables, vacaciones, gratificaciones distintas de las permitidas),
reservas de indemnización y pagos exentos al personal son las partidas que casi siempre quedan sin
ajustar. La fracción XXX trae el factor de 0.53 y el factor de 0.47 (no son tasas: son factores de
la fracción).

### A.4 Depreciación fiscal — artículos 31, 34 y 36

Artículo 31, cita textual: «Las inversiones únicamente se podrán deducir mediante la aplicación, en
cada ejercicio, de los por cientos máximos autorizados por esta Ley, sobre el monto original de la
inversión, con las limitaciones en deducciones que, en su caso, establezca esta Ley.»

Artículo 31, cita textual (inicio de la deducción): «Las inversiones empezarán a deducirse, a
elección del contribuyente, a partir del ejercicio en que se inicie la utilización de los bienes o
desde el ejercicio siguiente.»

Artículo 31, cita textual (monto original): «El monto original de la inversión comprende, además del
precio del bien, los impuestos efectivamente pagados con motivo de la adquisición o importación del
mismo a excepción del impuesto al valor agregado.»

Artículo 34, cita textual (por cientos máximos autorizados, activos fijos por tipo de bien):
- «b) 5% en los demás casos, incluyendo las instalaciones, adiciones, reparaciones, mejoras,
  adaptaciones, así como cualquier otra construcción que se realice en un lote minero» (construcciones).
- «III. 10% para mobiliario y equipo de oficina.»
- «IV. 6% para embarcaciones.»
- «VI. 25% para automóviles, autobuses, camiones de carga, tractocamiones, montacargas y remolques.»
- «VII. 30% para computadoras personales de escritorio y portátiles; servidores; impresoras, lectores
  ópticos, graficadores, lectores de código de barras, digitalizadores, unidades de almacenamiento
  externo y concentradores de redes de cómputo.»
- «VIII. 35% para dados, troqueles, moldes, matrices y herramental.»

Artículo 36, fracción II, cita textual: «Las inversiones en automóviles sólo serán deducibles hasta
por un monto de $175,000.00. Tratándose de inversiones realizadas en automóviles cuya propulsión sea
a través de baterías eléctricas recargables, así como los automóviles eléctricos que además cuenten
con motor de combustión interna o con motor accionado por hidrógeno, sólo serán deducibles hasta por
un monto de $250,000.00.»

Uso: la diferencia de depreciación casi nunca es un error de captura; es que el porcentaje contable
no coincide con el máximo fiscal y que el inicio de la deducción depende de la fecha de utilización.
El tope de $175,000.00 en automóviles obliga a separar la parte no deducible.

### A.5 Inventarios — artículo 41

Cita textual: «Los contribuyentes, podrán optar por cualquiera de los métodos de valuación de
inventarios que se señalan a continuación: I. Primeras entradas primeras salidas (PEPS). II. Costo
identificado. III. Costo promedio. IV. Detallista.»

Cita textual: «Los contribuyentes que enajenen mercancías que se puedan identificar por número de
serie y su costo exceda de $50,000.00, únicamente deberán emplear el método de costo identificado.»

Cita textual: «Una vez elegido el método en los términos de este artículo, se deberá utilizar el
mismo durante un periodo mínimo de cinco ejercicios. Cuando los contribuyentes para efectos
contables utilicen un método distinto a los señalados en este artículo, podrán seguir utilizándolo
para valuar sus inventarios para efectos contables, siempre que lleven un registro de la diferencia
del costo de las mercancías que exista entre el método de valuación utilizado por el contribuyente
para efectos contables y el método a que se refiere este artículo.»

Uso: el artículo 41 permite método contable distinto del fiscal, pero exige registro de la
diferencia. Ese registro ES el papel de trabajo de la conciliación de inventarios.

### A.6 Ajuste anual por inflación — artículos 44 y 45

Cita textual (artículo 44): «Las personas morales determinarán, al cierre de cada ejercicio, el
ajuste anual por inflación, como sigue: I. Determinarán el saldo promedio anual de sus deudas y el
saldo promedio anual de sus créditos. El saldo promedio anual de los créditos o deudas será la suma
de los saldos al último día de cada uno de los meses del ejercicio, dividida entre el número de
meses del ejercicio. No se incluirán en el saldo del último día de cada mes los intereses que se
devenguen en el mes.»

Cita textual (artículo 44, fracción II): «Cuando el saldo promedio anual de las deudas sea mayor que
el saldo promedio anual de los créditos, la diferencia se multiplicará por el factor de ajuste anual
y el resultado será el ajuste anual por inflación acumulable. Cuando el saldo promedio anual de los
créditos sea mayor que el saldo promedio anual de las deudas, la diferencia se multiplicará por el
factor de ajuste anual y el resultado será el ajuste anual por inflación deducible.»

Cita textual (artículo 44, fracción III): «El factor de ajuste anual será el que se obtenga de
restar la unidad al cociente que se obtenga de dividir el Índice Nacional de Precios al Consumidor
del último mes del ejercicio de que se trate entre el citado índice del último mes del ejercicio
inmediato anterior.»

Cita textual (artículo 45): «Para los efectos del artículo anterior, se considerará crédito, el
derecho que tiene una persona acreedora a recibir de otra deudora una cantidad en numerario...»

Cita textual (artículo 45, fracción VII, exclusiones): «El efectivo en caja.»

Cita textual (artículo 45, fracción V): «Cualquier ingreso cuya acumulación esté condicionada a su
percepción efectiva.»

Uso: el ajuste anual por inflación es una partida exclusivamente fiscal; la contabilidad no la
registra como ingreso ni como gasto del estado de resultados, así que siempre queda como ajuste del
puente. La lista de qué es crédito y qué no (efectivo en caja, impuestos, anticipos) es donde se
equivocan los papeles de trabajo.

### A.7 Pérdidas fiscales — artículo 57

Cita textual: «La pérdida fiscal se obtendrá de la diferencia entre los ingresos acumulables del
ejercicio y las deducciones autorizadas por esta Ley, cuando el monto de estas últimas sea mayor que
los ingresos.»

Cita textual: «La pérdida fiscal ocurrida en un ejercicio podrá disminuirse de la utilidad fiscal de
los diez ejercicios siguientes hasta agotarla.»

Cita textual: «Cuando el contribuyente no disminuya en un ejercicio la pérdida fiscal de ejercicios
anteriores, pudiendo haberlo hecho conforme a este artículo, perderá el derecho a hacerlo en los
ejercicios posteriores y hasta por la cantidad en la que pudo haberlo efectuado.»

Uso: el derecho a aplicar la pérdida se pierde si se pudo aplicar y no se hizo. Es un control que se
revisa en el cierre, no después.

### A.8 Obligaciones de cierre — artículo 76

Cita textual (fracción I): «Llevar la contabilidad de conformidad con el Código Fiscal de la
Federación, su Reglamento y el Reglamento de esta Ley, y efectuar los registros en la misma.»

Cita textual (fracción IV): «Formular un estado de posición financiera y levantar inventario de
existencias a la fecha en que termine el ejercicio, de acuerdo con las disposiciones reglamentarias
respectivas.»

Cita textual (fracción V): «Presentar declaración en la que se determine el resultado fiscal del
ejercicio o la utilidad gravable del mismo y el monto del impuesto correspondiente, ante las
oficinas autorizadas, dentro de los tres meses siguientes a la fecha en que termine dicho ejercicio.
En dicha declaración también se determinarán la utilidad fiscal y el monto que corresponda a la
participación de los trabajadores en las utilidades de la empresa.»

### A.9 Personas físicas con actividad empresarial — artículo 150

Cita textual: «Las personas físicas que obtengan ingresos en un año de calendario, a excepción de
los exentos y de aquéllos por los que se haya pagado impuesto definitivo, están obligadas a pagar su
impuesto anual mediante declaración que presentarán en el mes de abril del año siguiente, ante las
oficinas autorizadas.»

Uso: la conciliación contable fiscal del despacho no termina en marzo; la de las personas físicas
cierra en abril.

---

## B. Código Fiscal de la Federación (última reforma DOF 09-04-2026)

Fuente: Cámara de Diputados, Código Fiscal de la Federación, https://www.diputados.gob.mx/LeyesBiblio/pdf/CFF.pdf
Consultado 2026-12-01.

Artículo 28, fracción I, apartado A, cita textual: «Para efectos fiscales, la contabilidad se
integra por: A. Los libros, sistemas y registros contables, papeles de trabajo, estados de cuenta,
cuentas especiales, libros y registros sociales, control de inventarios y método de valuación,
discos y cintas o cualquier otro medio procesable de almacenamiento de datos, los equipos o sistemas
electrónicos de registro fiscal y sus respectivos registros, además de la documentación comprobatoria
de los asientos respectivos, así como toda la documentación e información relacionada con el
cumplimiento de las disposiciones fiscales, la que acredite sus ingresos y deducciones, y la que
obliguen otras leyes.»

Artículo 28, fracción III, cita textual: «Los registros o asientos que integran la contabilidad se
llevarán en medios electrónicos conforme lo establezcan el Reglamento de este Código y las
disposiciones de carácter general que emita el Servicio de Administración Tributaria. La
documentación comprobatoria de dichos registros o asientos deberá estar disponible en el domicilio
fiscal del contribuyente.»

Artículo 28, fracción IV, cita textual: «Ingresarán de forma mensual su información contable a
través de la página de Internet del Servicio de Administración Tributaria, de conformidad con
reglas de carácter general que se emitan para tal efecto.»

Artículo 29-A, cita textual (encabezado): «Los comprobantes fiscales digitales a que se refiere el
artículo 29 de este Código, deberán contener los siguientes requisitos: I. La clave del Registro
Federal de Contribuyentes, nombre o razón social de quien los expida y el régimen fiscal en que
tributen... III. El lugar y fecha de expedición. IV. La clave del Registro Federal de
Contribuyentes, nombre o razón social; así como el código postal del domicilio fiscal de la persona
a favor de quien se expida, asimismo, se debe indicar la clave del uso fiscal que el receptor le dará
al comprobante fiscal. V. La cantidad, unidad de medida y clase de los bienes o mercancías o
descripción del servicio o del uso o goce que amparen...»

Uso: el artículo 28 del CFF define que el control de inventarios y el método de valuación forman
parte de la contabilidad, y que la documentación comprobatoria debe estar disponible. Es el anclaje
legal de los papeles de trabajo: sin expediente, la diferencia no está soportada.

---

## C. Ley del Impuesto al Valor Agregado — DIOT (artículo 32, fracción VIII)

Fuente: Cámara de Diputados, LIVA, https://www.diputados.gob.mx/LeyesBiblio/pdf/LIVA.pdf (consultada
2026-12-01).

Cita textual: «Proporcionar mensualmente a las autoridades fiscales, a través de los medios y
formatos electrónicos que señale el Servicio de Administración Tributaria, la información
correspondiente sobre el pago, retención, acreditamiento y traslado del impuesto al valor agregado
en las operaciones con sus proveedores, desglosando el valor de los actos o actividades por tasa a la
cual trasladó o le fue trasladado el impuesto al valor agregado, incluyendo actividades por las que
el contribuyente no está obligado al pago, dicha información se presentará, a más tardar el día 17
del mes inmediato posterior al que corresponda dicha información.»

Uso: la conciliación de IVA del cierre se hace contra la DIOT y las declaraciones mensuales; el
plazo del día 17 explica por qué el último mes del ejercicio se cierra con información incompleta y
hay que reabrir enero.

---

## D. NIF D-4, Impuestos a la utilidad (CINIF) — para el ISR diferido

Fuente: texto de la NIF D-4 difundido por el CINIF y reproducido en el material del Consejo
(cofide.mx), consultado 2026-12-01: https://www.cofide.mx/hubfs/MaterialesCursos/Normas%20de%20Informacion%20Financiera%20D-4-1.pdf
La edición oficial es el Libro Electrónico NIF 2026 del CINIF (https://www.cinif.org.mx/).

Cita textual (1.1): «El objetivo de esta Norma de Información Financiera (NIF) es establecer las
normas particulares de valuación, presentación y revelación para el reconocimiento contable de los
impuestos a la utilidad, causado y diferido, devengados durante el periodo contable.»

Cita textual (2.5): «PASIVO POR IMPUESTO DIFERIDO Es el impuesto a la utilidad pagadero en periodos
futuros derivado de diferencias temporales acumulables.»

Cita textual (2.6): «ACTIVO POR IMPUESTO DIFERIDO Es el impuesto a la utilidad recuperable en
periodos futuros derivado de diferencias temporales deducibles, de pérdidas fiscales por amortizar y
de créditos fiscales por aprovechar, según proceda.»

Cita textual (2.7): «DIFERENCIA TEMPORAL Es la diferencia entre el valor contable de un activo o de
un pasivo y su valor fiscal y, a la vez, puede ser deducible o acumulable para efectos fiscales en el
futuro.»

Cita textual (2.10): «TASA DE IMPUESTO CAUSADO Es la tasa promulgada y establecida en las
disposiciones fiscales a la fecha de los estados financieros que se utiliza para el cálculo del
impuesto causado.»

Cita textual (2.11): «TASA DE IMPUESTO DIFERIDO Es la tasa promulgada o sustancialmente promulgada en
las disposiciones fiscales a la fecha de los estados financieros y, según se prevé, es la tasa que se
utilizará para el cálculo del impuesto que se causará en la fecha de la reversión de las diferencias
temporales o, en su caso, de la amortización de las pérdidas fiscales.»

Cita textual (2.12): «TASA EFECTIVA DE IMPUESTO Es la tasa que resulta de dividir el impuesto a la
utilidad del periodo (suma de impuesto causado e impuesto diferido) entre la utilidad antes del
impuesto a la utilidad.»

Uso: el ISR diferido no cambia el impuesto a pagar del ejercicio; se reconoce con el método de
activos y pasivos y se mide con la tasa que se espera al revertirse la diferencia. La NIF D-4 llama
«recuperable» al activo: si la recuperación deja de ser probable, el activo se deteriora. Esto se
vuelve crítico con el límite a pérdidas que entra en 2027 (bloque G).

---

## E. SAT — fechas y aplicativos de la declaración anual de personas morales

Fuente: SAT, minisitio Declaración Anual Empresas,
https://www.sat.gob.mx/minisitio/DeclaracionAnual/Empresas/quienes_deben_presentarla.html
Consultado 2026-12-01.

Cita textual: «Fechas límite para presentar la declaración anual, según el régimen fiscal: Personas
morales sin fines de lucro: 16 de febrero de 2026... Régimen General: 31 de marzo de 2026... Régimen
Simplificado de Confianza: 31 de marzo de 2026... Régimen Opcional para Grupos de Sociedades: 31 de
marzo de 2026... Régimen de los Coordinados: 31 de marzo de 2026... Régimen de Actividades
Agrícolas, Ganaderas, Silvícolas y Pesqueras: 31 de marzo de 2026.»

Aplicativo: https://anualpm.clouda.sat.gob.mx/MoralesV2 (régimen general y RESICO).

Cita textual (guía de llenado de estados financieros, documento oficial del minisitio): «Guía de
llenado: Estados financieros»
https://www.sat.gob.mx/minisitio/DeclaracionAnual/Empresas/documentos/GuiaLlenado_EstadosFinancieros.pdf

Uso: la fecha del 31 de marzo es la que el SAT publica; para el ejercicio 2026 corresponde el 31 de
marzo de 2027 (tres meses después del cierre, artículo 9 y artículo 76 de la LISR). Los estados
financieros se capturan en la propia declaración: la conciliación es el paso previo.

---

## F. Cifras calculadas para los ejemplos (cálculos declarados, no datos de norma)

Ejercicio ilustrativo: persona moral del régimen general, ejercicio 2026. Supuestos explícitos en el
artículo. Todas las cifras de los ejemplos se derivan de los datos de los bloques A a E:

- Utilidad contable antes de ISR y PTU: $1,000,000.00.
- Depreciación contable $240,000.00 contra depreciación fiscal $180,000.00 (diferencia temporal de
  $60,000.00; la contabilidad reconoció más gasto este año, el fisco reconocerá el resto después).
- Provisión de cuentas incobrables $45,000.00, no deducible (artículo 28, fracción VIII).
- Multa pagada $12,000.00, no deducible (artículo 28, fracción VI).
- Ajuste anual por inflación acumulable $30,000.00 (artículo 44).
- PTU causada y pagada en el ejercicio $95,000.00.
- Resultado fiscal del ejemplo: $1,000,000.00 + $60,000.00 (depreciación) + $45,000.00 (provisión)
  + $12,000.00 (multa) + $30,000.00 (inflación) = $1,147,000.00; menos la PTU pagada de $95,000.00
  = $1,052,000.00 de utilidad fiscal.
- ISR causado al 30% de $1,052,000.00 = $315,600.00.
- ISR diferido del ejemplo: la diferencia temporal de $60,000.00 genera un activo por impuesto
  diferido de $18,000.00 (30% de $60,000.00), porque la contabilidad ya reconoció ese gasto y el
  fisco lo reconocerá en los ejercicios siguientes; la provisión y la multa son permanentes y no
  generan impuesto diferido.
- Comprobación del límite de 2027 (artículo 78-B): empresa con ingresos acumulables de
  $60,000,000.00 y deducciones autorizadas de $42,000,000.00 (por debajo del techo de ingresos por el
  factor de 0.9667); el límite de sus deducciones sería $41,580,000.00 (factor de 0.9900), es decir,
  perdería $420,000.00 de deducción en el ejercicio, aplicables en los veinte ejercicios siguientes.

Estas cifras no se publican como dato normativo: se publican como ejemplo con supuestos declarados y
van en `calculos_realizados`.

---

## G. Reforma publicada el 13-11-2026 — vigente desde el 01-01-2027

Fuente: Decreto por el que se reforman, adicionan y derogan diversas disposiciones de la Ley del
Impuesto sobre la Renta y se expiden disposiciones de vigencia transitoria, DOF 13-11-2026,
https://www.diputados.gob.mx/LeyesBiblio/ref/lisr/LISR_ref09_13nov26.pdf (consultado 2026-12-01).

Cita textual (Transitorio Único): «El presente Decreto entrará en vigor el 1 de enero de 2027.»

Cita textual (Artículo 78-A): «Para efectos del artículo 9 de esta Ley, las personas morales
residentes en México que obtengan ingresos acumulables de los señalados en este Título superiores a
50 millones de pesos y determinen utilidad fiscal del ejercicio en términos del citado artículo 9,
aplicarán en el ejercicio de que se trate, sus deducciones autorizadas y pérdidas fiscales a que se
refiere este Título, conforme a los límites que se establecen en el presente Capítulo.»

Cita textual (Artículo 78-B, apartado A): «I. Cuando el total de las deducciones autorizadas a que
se refiere este Título sea menor o igual al resultado que se obtenga de multiplicar los ingresos
acumulables del ejercicio que corresponda por el factor de 0.9667, el límite de dichas deducciones
autorizadas será el monto que se obtenga como resultado de multiplicar el total de las deducciones
autorizadas a que se refiere este Título por el factor de 0.9900. II. Cuando el total de las
deducciones autorizadas a que se refiere este Título sea mayor al resultado que se obtenga de
multiplicar los ingresos acumulables del ejercicio que corresponda por el factor de 0.9667, el límite
de las deducciones autorizadas será igual a este último resultado.»

Cita textual (Artículo 78-B, apartado B): «Las deducciones autorizadas que no sean disminuidas de la
totalidad de los ingresos acumulables obtenidos en el ejercicio como consecuencia de la aplicación
del límite establecido en este artículo, podrán disminuirse en los veinte ejercicios siguientes hasta
agotarlas...»

Cita textual (Artículo 78-B, último párrafo): «Las deducciones pendientes de disminuir en términos de
este artículo no se considerarán pérdida fiscal para efectos del artículo 57 de esta Ley.»

Cita textual (Artículo 78-C): «el límite de las pérdidas fiscales pendientes de aplicar de ejercicios
anteriores que se podrá disminuir de la utilidad fiscal del ejercicio, será el monto que se obtenga
como resultado de multiplicar la utilidad fiscal del ejercicio, después de aplicar el límite a las
deducciones que establece el artículo 78-B de esta Ley, por el factor de 0.5000.»

Cita textual (Artículo 78-D): «las personas morales residentes en México que en el ejercicio
inmediato anterior hayan obtenido ingresos acumulables de los señalados en este Título superiores a
50 millones de pesos, que cuenten con pérdida fiscal de ejercicios anteriores pendiente de disminuir
de las utilidades fiscales, sólo podrán disminuir por concepto de dicha pérdida fiscal el monto que
se obtenga como resultado de multiplicar la utilidad fiscal para el pago provisional... por el factor
de 0.5000.»

Cita textual (Artículo 78-E, excepciones, fracción VI): «Que en el ejercicio de que se trate tengan
menos de cinco ejercicios fiscales de haber obtenido su inscripción en el Registro Federal de
Contribuyentes.»

Cita textual (Artículo 78-E, otras excepciones): «I. Que tributen en el régimen de Coordinados...
II. Que tributen en el régimen de Actividades Agrícolas, Ganaderas, Silvícolas y Pesqueras... III.
Que lleven a cabo operaciones de maquila... IV. Que sean declarados en quiebra... V. Que apliquen los
beneficios fiscales consistentes en la deducción inmediata de inversiones o la deducción adicional de
gastos de capacitación... VIII. Las instituciones de seguros... IX. Que realicen la actividad de
expendio al público, distribución o comercialización de gasolinas y diésel...»

Cita textual (Artículo Primero, derogación): «se derogan... el Capítulo VI del Título II, que
comprende los artículos del 59, 60, 61, 62, 63, 64, 65, 66, 67, 68, 69, 70 y 71 de la Ley del
Impuesto sobre la Renta» (régimen opcional para grupos de sociedades).

Uso: nada de esto aplica al cierre del ejercicio 2026 — entra en vigor el 1 de enero de 2027. Se
publica porque (a) el cierre 2026 es el último con las reglas actuales, (b) el pasivo por ISR
diferido se mide con la norma promulgada a la fecha de los estados financieros (NIF D-4, 2.11), y
(c) la recuperabilidad del activo por pérdidas fiscales cambia de horizonte. El dato que NO se
publica: cualquier estimación de recaudación, cualquier cifra de «impacto» y cualquier fecha de
publicación distinta del 13-11-2026.

---

## H. Datos que NO se publican (no verificados o fuera de alcance)

| Dato | Por qué no se publica |
|---|---|
| Porcentaje de la PTU (10% de la utilidad gravable) | No se transcribió del artículo 123 constitucional en esta investigación; el artículo menciona la PTU sin tasa. |
| Tabla de tarifas del ISR de personas físicas | No aplica a la conciliación de personas morales y no se transcribió del Anexo 8 de la RMF 2026. |
| Factor de actualización y valor de la UMA 2026 | No se usa: los ejemplos no actualizan pérdidas ni deducciones. |
| Cifras de inflación (INPC) de 2026 | No se consultó el boletín del INEGI; el ejemplo usa un ajuste ya calculado, sin publicar el factor. |
| «Tasa única de IMSS» o cuotas patronales | Prohibido por el archivo normativo: no existe tasa única. |
| Reglas de la RMF 2026 sobre la declaración anual | No se transcribieron; se citan los artículos de la LISR y las fichas del SAT. |
| Montos de multas por no conciliar | Dependen de la infracción concreta del CFF; no se afirma ninguna cifra. |
| «El SAT detecta automáticamente la diferencia» | No hay fuente oficial que lo afirme así; se escribe como riesgo de revisión, con el artículo 28 del CFF como anclaje de la contabilidad. |
