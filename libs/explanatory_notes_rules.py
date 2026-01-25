import pdfplumber
import re
import json

def parse_notas_con_incisos(pdf_path):
    documentos_rag = []
    full_text = ""
    
    # 1. Extraer texto del PDF
    try:
        with pdfplumber.open(pdf_path) as pdf:
            for page in pdf.pages:
                text = page.extract_text()
                if text:
                    full_text += text + "\n"
    except Exception as e:
        return f"Error leyendo el PDF: {str(e)}"

    # 2. Separar por REGLAS (Ej: REGLA 1, REGLA 2...)
    # Usamos regex para encontrar "REGLA" seguido de un número
    patron_regla = r"(REGLA\s+\d+)"
    segmentos = re.split(patron_regla, full_text)
    
    # El split genera: [intro, REGLA 1, contenido_1, REGLA 2, contenido_2...]
    for i in range(1, len(segmentos), 2):
        nombre_regla = segmentos[i].strip()       # Ej: "REGLA 1"
        contenido_bruto = segmentos[i+1]          # Texto completo hasta la siguiente regla
        
        # 3. Aislar la sección "NOTA EXPLICATIVA"
        if "NOTA EXPLICATIVA" in contenido_bruto:
            partes = contenido_bruto.split("NOTA EXPLICATIVA", 1)
            # partes[0] es el texto legal de la regla (no lo guardamos en este JSON)
            texto_nota_completa = partes[1].strip()
            
            # 4. Dividir por Incisos (Números Romanos: I), II), III)...)
            # Regex: Salto de línea o inicio, espacios opcionales, números romanos, paréntesis de cierre
            # Usamos captura () en el número para saber cuál es.
            patron_inciso = r"(?:^|\n)\s*([IVX]+)\)\s"
            
            # re.split capturando el grupo devuelve: [texto_pre, I, texto_I, II, texto_II...]
            partes_incisos = re.split(patron_inciso, texto_nota_completa)
            
            # Si no hay incisos claros (lista corta), guardamos todo como un solo bloque
            if len(partes_incisos) < 2:
                 doc = {
                    "id": f"{nombre_regla.replace(' ', '_')}_unico",
                    "metadata": {
                        "regla": nombre_regla,
                        "inciso": "General",
                        "tipo": "nota_explicativa"
                    },
                    "page_content": f"{nombre_regla} - Nota Explicativa: {texto_nota_completa.strip()}"
                }
                 documentos_rag.append(doc)
            else:
                # Procesar los incisos encontrados
                # partes_incisos[0] suele ser intro vacía o texto antes del "I)"
                if partes_incisos[0].strip():
                    doc = {
                        "id": f"{nombre_regla.replace(' ', '_')}_intro",
                        "metadata": {"regla": nombre_regla, "inciso": "Intro", "tipo": "nota_explicativa"},
                        "page_content": f"{nombre_regla} - Introducción: {partes_incisos[0].strip()}"
                    }
                    documentos_rag.append(doc)

                # Iterar sobre los incisos (de 2 en 2: numero, contenido)
                for j in range(1, len(partes_incisos), 2):
                    num_romano = partes_incisos[j]
                    texto_inciso = partes_incisos[j+1]
                    
                    # Limpieza de saltos de línea y espacios múltiples dentro del párrafo
                    texto_limpio = re.sub(r'\s+', ' ', texto_inciso).strip()
                    
                    # Identificador único
                    id_doc = f"{nombre_regla.replace(' ', '_')}_{num_romano}"
                    
                    doc = {
                        "id": id_doc,
                        "metadata": {
                            "regla": nombre_regla,
                            "inciso": num_romano, # Ej: "IV"
                            "tipo": "nota_explicativa"
                        },
                        # ANCLAJE DE CONTEXTO: Fundamental para el RAG
                        "page_content": f"{nombre_regla}, Nota Explicativa, Inciso {num_romano}): {texto_limpio}"
                    }
                    documentos_rag.append(doc)
        else:
            print(f"Saltando {nombre_regla}: No se encontró sección NOTA EXPLICATIVA")

    return documentos_rag

# Ejecutar y Guardar
archivo_pdf = "./data/nota-explicativa-reglas.pdf"
datos = parse_notas_con_incisos(archivo_pdf)

if isinstance(datos, list):
    archivo_json = "./output/explanatory_notes_rules.json"
    with open(archivo_json, 'w', encoding='utf-8') as f:
        json.dump(datos, f, ensure_ascii=False, indent=4)
    print(f"Procesamiento completado. Se generaron {len(datos)} segmentos.")
    # Mostrar un ejemplo
    print(json.dumps(datos[:2], indent=2, ensure_ascii=False))
else:
    print(datos)