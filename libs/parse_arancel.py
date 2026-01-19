import re
import json
import os

class Note:
    def __init__(self, number, content):
        self.number = number # str
        self.content = re.sub(r'\s+', ' ', content).strip()

    def to_dict(self):
        return {
            "number": self.number,
            "content": self.content
        }

class Chapter:
    def __init__(self, number, description):
        self.number = number
        self.description = re.sub(r'\s+', ' ', description).strip()
        self.notes = []
        self.subheading_notes = []

    def add_note(self, note):
        self.notes.append(note)

    def add_subheading_note(self, note):
        self.subheading_notes.append(note)

    def to_dict(self):
        return {
            "chapter_number": self.number,
            "description": self.description,
            "notes": [note.to_dict() for note in self.notes],
            "subheading_notes": [note.to_dict() for note in self.subheading_notes]
        }

class Section:
    def __init__(self, roman_id, description):
        self.id = roman_id
        self.description = re.sub(r'\s+', ' ', description).strip()
        self.notes = []
        self.chapters = []
        self.subheading_notes = []

    def add_note(self, note):
        self.notes.append(note)

    def add_chapter(self, chapter):
        self.chapters.append(chapter)

    def add_subheading_note(self, note):
        self.subheading_notes.append(note)

    def to_dict(self):
        return {
            "section_id": self.id,
            "description": self.description,
            "notes": [note.to_dict() for note in self.notes],
            "subheading_notes": [note.to_dict() for note in self.subheading_notes],
            "chapters": [chap.to_dict() for chap in self.chapters]
        }

class Parser:
    def __init__(self, file_path):
        self.file_path = file_path
        self.sections = [] # List of Section objects
        self.current_section = None
        
        # Common text replacements for encoding errors
        self.replacements = [
            ("CAP?TULO", "CAPITULO"),
            ("Cap?tulo", "Capitulo"),
            ("SECCI?N", "SECCION"),
            ("Secci?n", "Seccion"),
            ("ART?CULOS", "ARTICULOS"),
            ("Art?culos", "Articulos"),
            ("AZ?CARES", "AZUCARES"),
            ("Az?cares", "Azucares"),
            ("az?cares", "azucares"),
            ("CONFITER?A", "CONFITERIA"),
            ("Confiter?a", "Confiteria"),
            ("confiter?a", "confiteria"),
            ("art?culos", "articulos"),
            ("art?culo", "articulo"),
            ("Art?culo", "Articulo"),
            ("qu?micamente", "quimicamente"),
            ("qu?mico", "quimico"),
            ("qu?mica", "quimica"),
            ("dise?ados", "diseñados"),
            ("dise?ado", "diseñado"),
            ("dise?ada", "diseñada"),
            ("dise?ar", "diseñar"),
            ("ni?os", "niños"),
            ("ni?as", "niñas"),
            ("esta?o", "estaño"),
            ("peque?as", "pequeñas"),
            ("peque?a", "pequeña"),
            ("peque?os", "pequeños"),
            ("peque?o", "pequeño"),
            ("ba?o", "baño"),
            ("dem?s", "demas"),
            ("m?s", "mas"),
            ("est?n", "estan"),
            ("te?idos", "teñidos"),
            ("se?ales", "señales"),
            ("se?al", "señal"),
            ("acompa?ada", "acompañada"),
            ("s?", "si"), # Risk of false positive? "si" vs "se"? "s?" appeared 3 times. "sí" (yes) likely.
            (" 1?", " 1º"),
            (" 2?", " 2º"),
            (" 3?", " 3º"),
            (" 4?", " 4º"),
            (" 1?)", " 1º)"),
            (" 2?)", " 2º)"),
            (" 3?)", " 3º)"),
            (" 4?)", " 4º)"),
        ]

    def clean_text(self, text):
        for bad, good in self.replacements:
            text = text.replace(bad, good)
        return text

    def parse(self):
        # Read the file
        with open(self.file_path, 'r', encoding='utf-8', errors='replace') as f:
            for line in f:
                self.process_line(line)
        return self.sections

    def process_line(self, line):
        # Line format: 1@NC@ ... content
        match_start = re.match(r'^1@(\d+)@', line)
        if not match_start:
            return 
        
        # Remove the prefix
        raw_content = line[match_start.end():]
        
        # Clean the content of known encoding errors
        raw_content = self.clean_text(raw_content)
        
        # Clean up known prefixes like "NOTA AL LECTOR: ... ."
        # Look for "NOTA AL LECTOR:" and remove everything until the next "SECCION" or "CAPITULO" or just up to the end of the sentence?
        # The file structure seems to put "NOTA AL LECTOR..." then headers.
        # But we can just find where "SECCION" or "CAPITULO" starts.
        
        # Use regex to find SECCION and CAPITULO with potential encoding errors (e.g. CAP?TULO)
        sec_pattern = r'SECCI[OÓ\?]N\s'
        cap_pattern = r'CAP[IÍ\?]TULO\s'
        
        m_sec = re.search(sec_pattern, raw_content)
        idx_sec = m_sec.start() if m_sec else -1
        
        m_cap = re.search(cap_pattern, raw_content)
        idx_cap = m_cap.start() if m_cap else -1
        
        start_idx = 0
        if idx_sec != -1 and (idx_cap == -1 or idx_sec < idx_cap):
             start_idx = idx_sec
        elif idx_cap != -1:
             start_idx = idx_cap
        
        content = raw_content[start_idx:]
        
        # Now parse this clean content
        # It may contain a SECTION part and a CHAPTER part
        
        m_sec_new = re.search(sec_pattern, content)
        idx_sec_new = m_sec_new.start() if m_sec_new else -1
        
        m_cap_new = re.search(cap_pattern, content)
        idx_cap_new = m_cap_new.start() if m_cap_new else -1
        
        section_text = None
        chapter_text = None
        
        if idx_sec_new != -1 and (idx_cap_new == -1 or idx_sec_new < idx_cap_new):
            if idx_cap_new != -1:
                section_text = content[idx_sec_new:idx_cap_new]
                chapter_text = content[idx_cap_new:]
            else:
                section_text = content[idx_sec_new:]
        elif idx_cap_new != -1:
            chapter_text = content[idx_cap_new:]
        
        if section_text:
            self.parse_section(section_text)
            
        if chapter_text:
            self.parse_chapter(chapter_text)

    def parse_section(self, text):
        # SECCION [ID] [DESC] [Notes...]
        # Allow SECCION, SECCIÓN, SECCI?N
        pattern = r'SECCI[OÓ\?]N\s+([IVXLCDM]+)\s+(.+)'
        m = re.match(pattern, text, re.DOTALL)
        if m:
            sec_id = m.group(1)
            rest = m.group(2)
            
            # Find start of notes
            note_match = re.search(r'(?:\s+)(Nota\.|Notas\.)', rest)
            
            desc = rest
            notes_text = ""
            
            if note_match:
                desc = rest[:note_match.start()]
                notes_text = rest[note_match.end():]
            
            new_section = Section(sec_id, desc)
            self.sections.append(new_section)
            self.current_section = new_section
            
            if notes_text:
                self.extract_and_add_notes(notes_text, new_section.add_note)

            # Identify Subpartida notes
            sub_match = re.search(r'(?:^|[\.\s]\s+)(Nota de subpartida\.?|Notas de subpartida\.?|NOTA DE SUBPARTIDA\.?)(?=\s+\d)', rest, re.IGNORECASE)
            
            main_block = rest
            sub_text = ""
            
            if sub_match:
                main_block = rest[:sub_match.start()]
                sub_text = rest[sub_match.end():]

            if sub_text:
                self.extract_and_add_notes(sub_text, new_section.add_subheading_note)

    def parse_chapter(self, text):
        # CAPITULO [NUM] [DESC] [Notes...] [Subpartida Notes...]
        # Allow CAPITULO, CAPÍTULO, CAP?TULO
        pattern = r'CAP[IÍ\?]TULO\s+(\d+)\s+(.+)'
        m = re.match(pattern, text, re.DOTALL)
        if m:
            cap_num = m.group(1)
            rest = m.group(2)
            
            # Identify Subpartida notes
            sub_match = re.search(r'(?:^|[\.\s]\s+)(Nota de subpartida\.?|Notas de subpartida\.?|NOTA DE SUBPARTIDA\.?)(?=\s+\d)', rest, re.IGNORECASE)
            
            main_block = rest
            sub_text = ""
            
            if sub_match:
                main_block = rest[:sub_match.start()]
                sub_text = rest[sub_match.end():]
            
            # Identify Chapter Notes in main_block
            note_match = re.search(r'(?:\s+)(Nota\.|Notas\.)', main_block)
            
            desc = main_block
            notes_text = ""
            
            if note_match:
                desc = main_block[:note_match.start()]
                notes_text = main_block[note_match.end():]
            
            new_chapter = Chapter(cap_num, desc)
            
            if self.current_section:
                self.current_section.add_chapter(new_chapter)
            else:
                 # No section? Make a dummy one or append to list if we were returning chapters.
                 # But structure implies Sections list.
                 # We can create a loose one.
                 pass
            
            if notes_text:
                self.extract_and_add_notes(notes_text, new_chapter.add_note)
            
            if sub_text:
                self.extract_and_add_notes(sub_text, new_chapter.add_subheading_note)

    def extract_and_add_notes(self, text, add_callback):
        # We look for " 1. ", " 2. " etc.
        # But we also handle "1.Text" (no space) which happens in source.
        # We MUST avoid "2.5" or "30.02" (decimals/codes).
        # So we look for digit + dot + (Space OR Letter OR EndOfString).
        # We also require whitespace before the digit (ensured by adding space to text).
        
        pattern = r'(?<=\s)(\d+)\.(?=\s|[a-zA-Z]|$)'
        parts = re.split(pattern, " " + text) 
        # Adding space to ensure first "1." is matched if it's at start of valid text
        
        if len(parts) < 2:
            # No numbered notes found. Treat entire text as one unnumbered note?
            # Or assume text might be just whitespace
            if text.strip():
                # Check if it looks like a note
                add_callback(Note("", text))
            return

        # parts[0] is preamble/garbage
        # parts[1] is number, parts[2] content...
        
        # We reconstruct notes
        current_expected = 1
        current_content_accumulator = parts[0].strip() # This might be part of previous context or preamble?
        # Usually preamble is empty if we split correctly at "Nota."
        
        # However, if regex split matched "7." prematurely, we need to merge.
        
        # We will iterate and build notes list
        parsed_notes = []
        
        # Iterate over pairs
        for i in range(1, len(parts), 2):
            num_str = parts[i]
            content_chunk = parts[i+1]
            
            try:
                num = int(num_str)
            except ValueError:
                num = -1
            
            if num == current_expected:
                # Valid start of new note
                # Save previous accumulator to previous note if exists
                if parsed_notes:
                    parsed_notes[-1].content += " " + current_content_accumulator
                
                # Create new note
                new_note = Note(str(num), "")
                parsed_notes.append(new_note)
                
                # unexpected junk?
                # Actually, current_content_accumulator holds text found BEFORE this number.
                # If parsed_notes is empty, it means this is Note 1.
                # Any text in accumulator belongs to preamble? Or is junk?
                # Usually junk/whitespace after "Notas.".
                
                current_content_accumulator = content_chunk
                current_expected += 1
            else:
                # False alarm (e.g. "Capitulo 7.")
                # Treat this number and content as part of the current accumulator
                current_content_accumulator += " " + num_str + ". " + content_chunk
                
        # Final accumulator belongs to the last note
        if parsed_notes:
            parsed_notes[-1].content += " " + current_content_accumulator
        else:
             # No valid sequence 1 found?
             # Maybe text is "Nota. Unique note without number."
             # But our split wouldn't happen if no "d."
             # If split happened (e.g. found "7.") but we never found "1":
             # Then we treat everything as one note?
             full_text = text
             add_callback(Note("", full_text))
             return

        for n in parsed_notes:
             # Clean up content
             n.content = re.sub(r'\s+', ' ', n.content).strip()
             add_callback(n)

if __name__ == "__main__":
    input_file = './data/capitulo.txt'
    output_file = './output/arancel_parsed.json'
    
    parser = Parser(input_file)
    sections = parser.parse()
    
    data = [s.to_dict() for s in sections]
    
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        
    print(f"Parsed {len(sections)} sections.")
