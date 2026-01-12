
import json
import re

# Load Chapter/Section info from previously flattened file
# We will use this to lookup Section/Chapter descriptions based on Chapter ID (first 2 digits of code)
def load_chapter_data(flattened_json_path):
    with open(flattened_json_path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    
    # Create a map: Chapter ID -> {section_desc, chapter_desc, section_id}
    # We iterate and find "Nota de Capitulo" or "Nota de Seccion".
    # Actually, simpler: we need a map of Chapter ID "01" -> Description "ANIMALES VIVOS..."
    # and Chapter ID "01" -> Section Description "ANIMALES VIVOS..."
    
    # We can infer this from the metadata of items where 'capitulo_id' is set.
    
    chapter_map = {}
    
    for item in data:
        meta = item.get('metadata', {})
        cap_id = meta.get('capitulo_id')
        if cap_id and cap_id != "N/A":
            # Normalize cap_id to 2 digits "1" -> "01"
            cap_key = cap_id.zfill(2)
            if cap_key not in chapter_map:
                chapter_map[cap_key] = {
                    "seccion_desc": meta.get('seccion_desc', ''),
                    "seccion_id": meta.get('seccion_id', ''),
                    "capitulo_desc": meta.get('capitulo_desc', '')
                }
    return chapter_map

def clean_text_field(text):
    if not isinstance(text, str):
        return ""
        
    replacements = [
        ("CAP?TULO", "CAPITULO"),
        ("Cap?tulo", "Capitulo"),
        ("?nicamente", "unicamente"),
        ("?ntegramente", "integramente"),
        ("?ndice", "indice"),
        ("?cido", "acido"),
        ("?lcalis", "alcalis"),
        ("?n", "ón"), # grabaci?n -> grabación, reproducci?n -> reproducción
        ("?s", "ás"), # dem?s -> demás, m?s -> más
        ("?rea", "área"),
        ("?rbol", "árbol"),
        ("?rganos", "órganos"),
        ("?ptica", "óptica"),
        ("?xido", "óxido"),
        ("mar?", "marí"), 
        ("tuber?a", "tubería"),
        ("fr?o", "frío"),
        ("vac?o", "vacío"),
        ("d?", "día"), # d?a -> día
        ("energ?a", "energía"),
        ("m?vil", "móvil"),
        ("autom?vil", "automóvil"),
        ("art?culo", "artículo"),
        ("electr?nico", "electrónico"),
        ("cl?nico", "clínico"),
        ("qu?mico", "químico"),
        ("acompa?ado", "acompañado"),
        ("dise?o", "diseño"),
        ("ba?o", "baño"),
        ("pa?o", "paño"),
        ("ca?a", "caña"),
        ("ni?o", "niño"),
        ("peque?o", "pequeño"),
        ("t?cnica", "técnica"),
        ("?t", "út"), # ?til -> útil (risky?)
        ("?l", "úl"),
        ("?a", "ía"), # bater?a -> batería - Risky if it overlaps with others? "compa?ia" -> "compañia" (no, compañía).
        # Fallback for ? that are likely ñ in specific contexts
        ("a?o", "año"),
        ("tama?o", "tamaño"),
        ("m?quina", "máquina"),
        ("autom?tica", "automática"),
        ("mec?nica", "mecánica"),
        ("din?mica", "dinámica"),
        ("hidr?ulica", "hidráulica"),
        ("neum?tica", "neumática"),
        ("el?ctrica", "eléctrica"),
        ("c?mara", "cámara"),
        ("pl?stico", "plástico"),
        ("met?lico", "metálico"),
        ("ceram?ica", "cerámica"),
        ("inorg?nico", "inorgánico"),
        ("org?nico", "orgánico"),
        ("fís?co", "físico"),
        ("qu?mico", "químico"), # Added again just in case
        ("farmac?utico", "farmacéutico"),
        ("bás?co", "básico"),
        ("ác?do", "ácido"),
        ("est?tico", "estático"),
        ("magn?tico", "magnético"),
        ("ópt?co", "óptico"),
        ("t?rmico", "térmico"),
        ("l?mpara", "lámpara"),
        ("im?genes", "imágenes"),
        ("televisi?n", "televisión"),
        ("t?xtil", "textil"), # False positive risk? "t?xtil" -> "textil" usually no accent
        ("p?lvora", "pólvora"),
        ("ex?menes", "exámenes"),
        ("m?dico", "médico"),
        ("quir?rgico", "quirúrgico"),
        ("odontol?gico", "odontológico"),
        ("ortop?dico", "ortopédico"),
        ("?seo", "óseo"),
    ]
    
    # Apply specific long-match replacements first
    for bad, good in replacements:
        if len(bad) > 2:
             text = text.replace(bad, good)
             text = text.replace(bad.upper(), good.upper()) # approximate uppercasing
             
    # Apply short suffixes
    for bad, good in [("?n", "ón"), ("?s", "ás")]:
        text = text.replace(bad, good)
        text = text.replace(bad.upper(), "ÓN") # Fix upper case separately if needed

    # Fix remaining common ? = ñ cases or generic ? removal?
    # If we still have ?, it's likely ñ (e.g. "espa?ol").
    # But be careful of "3?" -> "3º".
    text = text.replace("?", "ñ") 

    # Normal cleanup
    text = re.sub(r'^[\-\s]+', '', text)
    text = re.sub(r'\s+', ' ', text)
    return text.strip()

def process_nomenclador(input_file, chapter_map, output_file):
    records = []
    
    # State tracking using a dictionary for levels to easy access/overwrite
    # Levels:
    # 0: Partida (XX.XX)
    # 1: Subpartida (XXXX.XX)
    # 2: NCM L1 (XXXX.XX.X)
    # 3: NCM (XXXX.XX.XX)
    # 4: SIM L1 (XXXX.XX.XX.X)
    # 5: SIM L2 (XXXX.XX.XX.XX)
    # 6: SIM (XXXX.XX.XX.XXXC)
    
    # We store the FULL context object at each level to reconstruct parents
    context_stack = {} # key: level_index, value: {code, desc, id, ...}
    
    # HS Section Mapping (Standard)
    hs_sections = {
        "I": range(1, 6),
        "II": range(6, 15),
        "III": range(15, 16),
        "IV": range(16, 25),
        "V": range(25, 28),
        "VI": range(28, 39),
        "VII": range(39, 41),
        "VIII": range(41, 44),
        "IX": range(44, 47),
        "X": range(47, 50),
        "XI": range(50, 64),
        "XII": range(64, 68),
        "XIII": range(68, 71),
        "XIV": range(71, 72), # 71
        "XV": range(72, 84),
        "XVI": range(84, 86),
        "XVII": range(86, 90),
        "XVIII": range(90, 93),
        "XIX": range(93, 94), # 93
        "XX": range(94, 97),
        "XXI": range(97, 99) # 97-98? Nomenclator usually goes up to 97 or 99 depending on version.
    }
    
    def get_section_from_chapter(chap_str):
        try:
            c = int(chap_str)
            for sec, r in hs_sections.items():
                if c in r:
                    return sec
        except:
            pass
        return None

    with open(input_file, 'r', encoding='ISO-8859-1') as f:
        for line in f:
            if not line.strip():
                continue
            parts = line.split('@')
            if len(parts) < 11:
                continue
            
            code_raw = parts[1].strip()
            desc_raw = parts[10].strip()
            desc_clean = clean_text_field(desc_raw)
            # desc_clean = desc_clean.replace('?', 'ñ') # Handled in clean_text_field
 
            
            current_level = -1
            level_name = ""
            
            # Identify Level
            if re.match(r'^\d{2}\.\d{2}$', code_raw):
                current_level = 0
                level_name = "Partida"
            elif re.match(r'^\d{4}\.\d{2}$', code_raw):
                current_level = 1
                level_name = "Subpartida"
            elif re.match(r'^\d{4}\.\d{2}\.\d{1}$', code_raw):
                current_level = 2
                level_name = "NCM_L1"
            elif re.match(r'^\d{4}\.\d{2}\.\d{2}$', code_raw):
                current_level = 3
                level_name = "NCM"
            elif re.match(r'^\d{4}\.\d{2}\.\d{2}\.\d{1}$', code_raw):
                current_level = 4
                level_name = "SIM_L1"
            elif re.match(r'^\d{4}\.\d{2}\.\d{2}\.\d{2}$', code_raw):
                current_level = 5
                level_name = "SIM_L2"
            elif re.match(r'^\d{4}\.\d{2}\.\d{2}\.\d{3}[A-Z]$', code_raw):
                current_level = 6
                level_name = "SIM"
            else:
                # Fallback or ignores generic lines if they don't match pattern
                # There might be lines like "0101.2" which is 6 chars "XXXX.X" -> Wait, pattern 3 accounts for dot.
                # If file has "0101.2" (6 chars), it doesn't match XXXX.XX (7).
                # Does it fit 'XXXX.XX.X' (NCM L1)? No.
                # It seems '0101.2' is an implicit level? 
                # Actually, some Subpartidas are 1-dash, defined by just the first 5 digits (0101.2).
                # We should assume strict user definitions but handle "0101.2" case if it's common.
                # Let's treat "XXXX.X" as a variant of Subpartida or separate level?
                # User didn't specify XXXX.X. User specified XXXX.XX.
                # I will map roughly to nearest level or log it.
                # Exception: "0101.2" -> matches ^\d{4}\.\d{1}$ ?
                if re.match(r'^\d{4}\.\d{1}$', code_raw):
                     # Treat as special Subpartida level (Intermediate)
                     # We can slot it as Level 0.5 or Level 1 variant?
                     # If we have 0101.2 (L1) and then 0101.21 (L1)... 
                     # Hierarchy: 01.01 -> 0101.2 -> 0101.21 ...
                     # Let's use Level 1 (Subpartida) slot for simplicity or 2?
                     # Let's treat it as Level 1, but be aware later lines might overwrite it.
                     current_level = 1 
                     level_name = "Subpartida_Generica"
                else:
                    continue

            # Update Stack
            # Clear all levels > current_level
            context_stack[current_level] = {
                "code": code_raw,
                "desc": desc_clean,
                "id": code_raw
            }
            
            # Remove deeper levels from context (they are no longer valid parents)
            for l in range(current_level + 1, 7):
                if l in context_stack:
                    del context_stack[l]
            
            # Construct Parents
            chap_id = code_raw.replace('.','')[:2] 
            
            # Robust Section Mapping
            seccion_romana = get_section_from_chapter(chap_id)
            
            # Fallback to chapter map if needed for Descriptions (optional, since we removed Section Desc from text)
            # But we might want Section Description in metadata?
            chap_ctx = chapter_map.get(chap_id, {})
            # If our robust map found a section, use it for metadata
            final_seccion_id = seccion_romana if seccion_romana else chap_ctx.get('seccion_id')

            
            # Build text path
            desc_parts = []
            padres_codes = []
            
            # 1. Section (Excluded from text as per request, but kept in metadata)
            # if chap_ctx.get('seccion_desc'):
            #    desc_parts.append(chap_ctx['seccion_desc'])
                
            # 2. Chapter
            if chap_ctx.get('capitulo_desc'):
                desc_parts.append("Capítulo " + chap_ctx['capitulo_desc'])
            padres_codes.append(chap_id)
            
            # 3. Hierarchy from stack (0 to current_level)
            sorted_levels = sorted(context_stack.keys())
            for lvl in sorted_levels:
                # Include this level's description, even if it's the current one
                desc_text = context_stack[lvl]['desc']
                
                # Add labels for key levels if desired, or just text? 
                # User said: "Capítulo [DESC] > Partida [DESC] > ..."
                # This implies explicit labeling or just the slot?
                # "Partida [DESC]" could mean "Partida 01.01 Caballos" or just "Caballos".
                # Standard RAG usually prefers plain text: "Caballos > Reproductores".
                # I will adhere to "Description > Description" format but prefixed with "Capítulo" for the first one as requested.
                # Actually user wrote: "Capítulo [DESC] > Partida [DESC] > NCM [DESC] > SIM [DESC PROPIA]"
                # This likely means strictly the VALUE of the description. 
                # I will just join the descriptions.
                
                desc_parts.append(desc_text)
                
                if level_name != "Partida" or lvl < current_level:
                    if lvl < current_level:
                        padres_codes.append(context_stack[lvl]['code'])
            
            search_text = " > ".join([d for d in desc_parts if d])
            
            # Metadata
            meta = {
                "nivel": level_name,
                "seccion_id": final_seccion_id,
                "capitulo_id": chap_id,
                "partida_id": context_stack.get(0, {}).get('code'), # Root Partida
                "padres_codigos": padres_codes,
            }
            
             # Map rates
            rates_dict = {
                "derecho_exportacion": parts[2].strip(),
                "reintegro_extrazona": parts[3].strip(),
                "derecho_importacion_extrazona": parts[4].strip(),
                "reintegro_intrazona": parts[5].strip(),
                "derecho_importacion_intrazona": parts[6].strip(),
                "derecho_importacion_especifico_minimo": parts[7].strip()
            }
            # meta['arancel_base'] = ... removed
            
            # ID Generation Logic
            # SIM = 11+ chars (usually 11 digits + dots + letter ~ 16 chars)
            # NCM = 8 digits (10 chars with dots)
            # Subpartida = 6 digits (7 chars)
            # Partida = 4 digits (5 chars)
            
            prefix = "NCM_"
            # Check for SIM level or length
            if level_name.startswith("SIM") or len(code_raw) > 11:
                prefix = "SIM_"
            
            clean_id_suffix = code_raw.replace('.', '')
            
            obj = {
                "id": prefix + clean_id_suffix,
                "codigo": code_raw,
                "descripcion_propia": desc_clean,
                "texto_busqueda": search_text,
                "rates": rates_dict,
                "metadata": meta
            }
            
            records.append(obj)

    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(records, f, ensure_ascii=False, indent=2)

    print(f"Generated flattened NCM with {len(records)} items.")

if __name__ == "__main__":
    flattened_arancel_path = '/home/vasconcelosfer/AntigravityProjects/llm-comex/arancel_flattened.json'
    nomenclador_path = '/home/vasconcelosfer/AntigravityProjects/llm-comex/nomeclador/arancel/nomenclador.txt'
    output_path = '/home/vasconcelosfer/AntigravityProjects/llm-comex/nomenclador_flat_rag.json'
    
    chapter_map = load_chapter_data(flattened_arancel_path)
    process_nomenclador(nomenclador_path, chapter_map, output_path)
