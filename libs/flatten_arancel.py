import json
import re

def roman_to_int(s):
    rom_val = {'I': 1, 'V': 5, 'X': 10, 'L': 50, 'C': 100, 'D': 500, 'M': 1000}
    int_val = 0
    for i in range(len(s)):
        if i > 0 and rom_val[s[i]] > rom_val[s[i - 1]]:
            int_val += rom_val[s[i]] - 2 * rom_val[s[i - 1]]
        else:
            int_val += rom_val[s[i]]
    return int_val

def flatten_data(input_file, output_file):
    with open(input_file, 'r', encoding='utf-8') as f:
        data = json.load(f)

    flat_list = []

    for section in data:
        sec_roman = section.get('section_id', '')
        try:
            sec_num = roman_to_int(sec_roman)
        except:
            sec_num = sec_roman # Fallback if not valid roman

        sec_desc = section.get('description', '')

        # Section Notes
        for note in section.get('notes', []):
            note_num = note.get('number', '')
            # Clean note number for ID (remove dot if exists, usually it's just number string)
            safe_note_num = note_num.replace('.', '')
            
            item = {
                "id": f"sec_{sec_num}_nota_{safe_note_num}",
                "text": note.get('content', ''),
                "metadata": {
                    "tipo": "Nota de Seccion",
                    "seccion_id": sec_roman,
                    "seccion_desc": sec_desc,
                    "capitulo_id": "N/A",
                    "capitulo_desc": None,
                    "nota_numero": note_num
                }
            }
            flat_list.append(item)
        for note in section.get('subheading_notes', []):
                note_num = note.get('number', '')
                safe_note_num = note_num.replace('.', '') if note_num else "0"
                
                item = {
                    "id": f"sec_{sec_num}_subnota_{safe_note_num}",
                    "text": note.get('content', ''),
                    "metadata": {
                        "tipo": "Nota de Subpartida",
                        "seccion_id": sec_roman,
                        "seccion_desc": sec_desc,
                        "capitulo_id": "N/A",
                        "capitulo_desc": None,
                        "nota_numero": note_num
                    }
                }
                flat_list.append(item)

        # Chapters
        for chapter in section.get('chapters', []):
            cap_num = chapter.get('chapter_number', '')
            cap_desc = chapter.get('description', '')

            # Chapter Notes
            for note in chapter.get('notes', []):
                note_num = note.get('number', '')
                safe_note_num = note_num.replace('.', '')
                
                item = {
                    "id": f"sec_{sec_num}_cap_{cap_num}_nota_{safe_note_num}",
                    "text": note.get('content', ''),
                    "metadata": {
                        "tipo": "Nota de Capitulo",
                        "seccion_id": sec_roman,
                        "seccion_desc": sec_desc,
                        "capitulo_id": cap_num,
                        "capitulo_desc": cap_desc,
                        "nota_numero": note_num
                    }
                }
                flat_list.append(item)

            # Subheading Notes
            for note in chapter.get('subheading_notes', []):
                note_num = note.get('number', '')
                safe_note_num = note_num.replace('.', '') if note_num else "0"
                
                item = {
                    "id": f"sec_{sec_num}_cap_{cap_num}_subnota_{safe_note_num}",
                    "text": note.get('content', ''),
                    "metadata": {
                        "tipo": "Nota de Subpartida",
                        "seccion_id": sec_roman,
                        "seccion_desc": sec_desc,
                        "capitulo_id": cap_num,
                        "capitulo_desc": cap_desc,
                        "nota_numero": note_num
                    }
                }
                flat_list.append(item)

    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(flat_list, f, ensure_ascii=False, indent=2)

    print(f"Flattened data saved to {output_file}. Total items: {len(flat_list)}")

if __name__ == "__main__":
    input_path = './output/arancel_parsed.json'
    output_path = './output/arancel_flattened.json'
    flatten_data(input_path, output_path)
