import pdfplumber
import re
import json

def limpiar_texto_pdf(texto):
    """Limpia encabezados, pies de página y une palabras cortadas."""
    if not texto: return ""
    # Unir palabras cortadas por guión al final de línea (ej: "clasi- \n ficación")
    texto = re.sub(r'(\w+)-\s*\n\s*(\w+)', r'\1\2', texto)
    # Reemplazar saltos de línea por espacios simples
    texto = re.sub(r'\s*\n\s*', ' ', texto)
    # Eliminar espacios múltiples
    return re.sub(r'\s+', ' ', texto).strip()

def identificar_bloque(linea):
    """Detecta qué tipo de contenido empieza en esta línea."""
    linea = linea.strip()
    
    # 1. Reglas Generales (RGI)
    if re.search(r'^REGLA\s+\d+', linea, re.IGNORECASE):
        return "INICIO_REGLA", linea
        
    # 2. Inicio de Capítulo (Contexto)
    match_cap = re.match(r'^CAP[ÍI]TULO\s+(\d+)', linea, re.IGNORECASE)
    if match_cap:
        return "CAMBIO_CAPITULO", match_cap.group(1).zfill(2)

    # 3. Consideraciones Generales del Capítulo
    if re.match(r'^(CONSIDERACIONES\s+GENERALES|GENERALIDADES)', linea, re.IGNORECASE):
        return "INICIO_GENERAL", "GENERALIDADES"

    # 4. Partidas (ej: 01.01)
    # Buscamos 4 dígitos al inicio, punto opcional, seguidos de texto
    match_partida = re.match(r'^(\d{2}\.\d{2})', linea)
    if match_partida:
        return "INICIO_PARTIDA", match_partida.group(1)

    return "TEXTO", None

def parsear_notas_pdf_es(ruta_pdf):
    datos_rag = []
    
    # Estado actual
    capitulo_actual = "00" # 00 para RGI
    id_actual = None      # Ej: "RGI_1", "01.01", "GEN_CAP_01"
    tipo_actual = None    # "regla_general", "nota_partida", etc.
    buffer_texto = []

    print("Iniciando extracción del PDF...")

    with pdfplumber.open(ruta_pdf) as pdf:
        for i, pagina in enumerate(pdf.pages):
            # CROP: Ajuste visual para eliminar "--- PAGE X ---" y pies de página
            width, height = pagina.width, pagina.height
            # Recortamos 60px arriba y 60px abajo (ajustable)
            area_segura = pagina.crop((0, 60, width, height - 60))
            
            texto_pagina = area_segura.extract_text(layout=True)
            if not texto_pagina: continue
            
            lineas = texto_pagina.split('\n')

            for linea in lineas:
                linea = linea.strip()
                if len(linea) < 3: continue # Ignorar líneas muy cortas/basura

                accion, valor = identificar_bloque(linea)

                # --- LÓGICA DE TRANSICIÓN ---
                
                if accion == "CAMBIO_CAPITULO":
                    capitulo_actual = valor
                    # No guardamos la línea "CAPÍTULO X" como contenido, solo cambiamos contexto
                    print(f" -> Leyendo Capítulo {capitulo_actual}")
                    continue

                if accion in ["INICIO_REGLA", "INICIO_GENERAL", "INICIO_PARTIDA"]:
                    # 1. Cerrar bloque anterior si existe
                    if id_actual and buffer_texto:
                        contenido_limpio = limpiar_texto_pdf("\n".join(buffer_texto))
                        if len(contenido_limpio) > 10: # Evitar guardar basura
                            datos_rag.append({
                                "id_referencia": id_actual,
                                "tipo": tipo_actual,
                                "capitulo": capitulo_actual,
                                "contenido": contenido_limpio
                            })
                    
                    # 2. Iniciar nuevo bloque
                    buffer_texto = [linea] # Incluimos el título en el texto
                    
                    if accion == "INICIO_REGLA":
                        # Ej: valor="REGLA 1" -> id="RGI_REGLA_1"
                        tipo_actual = "regla_general"
                        # Extraer numero de regla para ID único
                        num_regla = re.search(r'\d+', valor).group(0)
                        id_actual = f"RGI_REGLA_{num_regla}"
                        capitulo_actual = "00" # Reset a contexto global

                    elif accion == "INICIO_GENERAL":
                        tipo_actual = "nota_explicativa_general"
                        id_actual = f"NE_GEN_CAP_{capitulo_actual}"

                    elif accion == "INICIO_PARTIDA":
                        tipo_actual = "nota_explicativa_partida"
                        id_actual = valor # Ej: "01.01"

                elif accion == "TEXTO":
                    # Solo acumulamos si ya estamos dentro de un bloque reconocido
                    if id_actual:
                        buffer_texto.append(linea)

        # Guardar el último bloque pendiente al final del archivo
        if id_actual and buffer_texto:
            datos_rag.append({
                "id_referencia": id_actual,
                "tipo": tipo_actual,
                "capitulo": capitulo_actual,
                "contenido": limpiar_texto_pdf("\n".join(buffer_texto))
            })

    return json.dumps(datos_rag, indent=2, ensure_ascii=False)

# Ejecución
try:
    json_output = parsear_notas_pdf_es("./data/Secc_I_a_V_unificado.pdf")
    
    # Verificación rápida
    datos = json.loads(json_output)
    print(f"\nProcesamiento finalizado. Se extrajeron {len(datos)} bloques.")
    
    # Imprimir ejemplos de cada tipo
    tipos_vistos = set()
    for d in datos:
        if d['tipo'] not in tipos_vistos:
            print(f"\n--- Ejemplo de {d['tipo']} ({d['id_referencia']}) ---")
            print(d['contenido'][:200] + "...")
            tipos_vistos.add(d['tipo'])

    # Guardar
    with open('notas_explicativas_es_rag.json', 'w', encoding='utf-8') as f:
        f.write(json_output)

except Exception as e:
    print(f"Error: {e}")