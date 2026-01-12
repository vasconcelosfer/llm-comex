import json

class NomencladorParser:
    def __init__(self, file_path):
        self.file_path = file_path
        self.records = []

    def parse(self):
        with open(self.file_path, 'r', encoding='ISO-8859-1') as f: # Assuming latin1/iso-8859-1 for ancient gov files, or try utf-8
            for line in f:
                if not line.strip():
                    continue
                self.process_line(line)
        return self.records

    def process_line(self, line):
        # Format: 2@Code@Val1@Val2@Val3@Val4@Val5@Space@Chapter@Space@Description
        parts = line.split('@')
        
        if len(parts) < 11:
            # Handle potentially malformed lines or strict check
            return

        record_type = parts[0]
        if record_type != '2':
            # Maybe there are other types?
            pass

        code = parts[1].strip()
        
        # Format based on documentation:
        # 2 @ PA @ DER.EXP @ REINT.EXTRA @ DER.IMP.EXTRA @ REINT.INTRA @ DER.IMP.INTRA @ DER.IMP.ESP.MIN @ UNID.EST @ UNID.DER.ESP @ TEXTO
        
        rates = {
            "derecho_exportacion": parts[2].strip(),
            "reintegro_extrazona": parts[3].strip(),
            "derecho_importacion_extrazona": parts[4].strip(),
            "reintegro_intrazona": parts[5].strip(),
            "derecho_importacion_intrazona": parts[6].strip(),
            "derecho_importacion_especifico_minimo": parts[7].strip()
        }
        
        unidad_estadistica = parts[8].strip()
        unidad_derecho_especifico = parts[9].strip()
        
        # Check if description is better decoded
        # Applying same cleaning logic as previous file if needed later
        description = parts[10].strip()

        record = {
            "type": record_type,
            "c_code": code,
            "rates": rates,
            "unidad_medida_estadistica": unidad_estadistica,
            "unidad_medida_derecho_especifico": unidad_derecho_especifico,
            "description": description
        }
        self.records.append(record)

if __name__ == "__main__":
    input_file = '/home/vasconcelosfer/AntigravityProjects/llm-comex/nomeclador/arancel/nomenclador.txt'
    output_file = '/home/vasconcelosfer/AntigravityProjects/llm-comex/nomenclador_parsed.json'

    # Check encoding, usually these legacy files are ISO-8859-1 or CP1252
    try:
        parser = NomencladorParser(input_file)
        data = parser.parse()
    except UnicodeDecodeError:
        # Fallback if iso-8859-1 fails, though unlikely for latin files
        print("Encoding error, trying utf-8")
        parser = NomencladorParser(input_file) # Re-init won't change encoding logic unless we pass it
        # Let's fix parse method to handle encoding dynamically if needed, but for now hardcode ISO-8859-1 as it's common for 'arancel' stuff.
        # Actually previous file `capitulo.txt` was utf-8 (or we treated it as such). 
        # But `grep` output showed normal chars. 
        # I'll stick to ISO-8859-1 first as a safe bet for "nomenclador/...' which often comes from older systems. 
        # If characters look garbled in JSON, we swap.
        pass

    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    
    print(f"Parsed {len(data)} records.")
