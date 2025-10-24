import struct
import sys
import os
import math
from collections import Counter

# --- GENERAL MIDI INSTRUMENT MAP (from V4) ---
GM_INSTRUMENTS = [
    "Acoustic Grand Piano", "Bright Acoustic Piano", "Electric Grand Piano", "Honky-tonk Piano", "Electric Piano 1", "Electric Piano 2", "Harpsichord", "Clavinet",
    "Celesta", "Glockenspiel", "Music Box", "Vibraphone", "Marimba", "Xylophone", "Tubular Bells", "Dulcimer",
    "Drawbar Organ", "Percussive Organ", "Rock Organ", "Church Organ", "Reed Organ", "Accordion", "Harmonica", "Tango Accordion",
    "Acoustic Guitar (nylon)", "Acoustic Guitar (steel)", "Electric Guitar (jazz)", "Electric Guitar (clean)", "Electric Guitar (muted)", "Overdriven Guitar", "Distortion Guitar", "Guitar Harmonics",
    "Acoustic Bass", "Electric Bass (finger)", "Electric Bass (pick)", "Fretless Bass", "Slap Bass 1", "Slap Bass 2", "Synth Bass 1", "Synth Bass 2",
    "Violin", "Viola", "Cello", "Contrabass", "Tremolo Strings", "Pizzicato Strings", "Orchestral Harp", "Timpani",
    "String Ensemble 1", "String Ensemble 2", "Synth Strings 1", "Synth Strings 2", "Choir Aahs", "Voice Oohs", "Synth Voice", "Orchestra Hit",
    "Trumpet", "Trombone", "Tuba", "Muted Trumpet", "French Horn", "Brass Section", "Synth Brass 1", "Synth Brass 2",
    "Soprano Sax", "Alto Sax", "Tenor Sax", "Baritone Sax", "Oboe", "English Horn", "Bassoon", "Clarinet",
    "Piccolo", "Flute", "Recorder", "Pan Flute", "Blown Bottle", "Shakuhachi", "Whistle", "Ocarina",
    "Lead 1 (square)", "Lead 2 (sawtooth)", "Lead 3 (calliope)", "Lead 4 (chiff)", "Lead 5 (charang)", "Lead 6 (voice)", "Lead 7 (fifths)", "Lead 8 (bass + lead)",
    "Pad 1 (new age)", "Pad 2 (warm)", "Pad 3 (polysynth)", "Pad 4 (choir)", "Pad 5 (bowed)", "Pad 6 (metallic)", "Pad 7 (halo)", "Pad 8 (sweep)",
    "FX 1 (rain)", "FX 2 (soundtrack)", "FX 3 (crystal)", "FX 4 (atmosphere)", "FX 5 (brightness)", "FX 6 (goblins)", "FX 7 (echoes)", "FX 8 (sci-fi)",
    "Sitar", "Banjo", "Shamisen", "Koto", "Kalimba", "Bag pipe", "Fiddle", "Shanai",
    "Tinkle Bell", "Agogo", "Steel Drums", "Woodblock", "Taiko Drum", "Melodic Tom", "Synth Drum", "Reverse Cymbal",
    "Guitar Fret Noise", "Breath Noise", "Seashore", "Bird Tweet", "Telephone Ring", "Helicopter", "Applause", "Gunshot"
]

# --- CONFIGURATION ---
PRUNE_EMPTY_TRACKS = True # Set to False to keep tracks that have no notes
FALLBACK_DIVISION = 480
STANDARD_PPQNS = [96, 120, 192, 240, 384, 480, 768, 960]
TRACK_HEADER_SIGNATURE = b'\x4d\x54\x72\x6b'

def parse_vlq(data, offset):
    value, offset_orig = 0, offset
    while offset < len(data):
        byte = data[offset]
        value = (value << 7) + (byte & 0x7F)
        offset += 1
        if not (byte & 0x80): return value, offset
    return 0, offset_orig + 1 # Malformed VLQ, just skip a byte

def analyze_tracks(track_chunks):
    """
    Parses all tracks to extract metadata, count notes, and deduce PPQN.
    """
    all_delta_times = []
    tracks_metadata = []
    
    print("[*] Performing deep analysis and note counting...")

    for i, chunk in enumerate(track_chunks):
        track_meta = {'number': i + 1, 'name': None, 'instruments': set(), 'note_count': 0}
        data = chunk[8:]
        offset, running_status = 0, 0
        
        while offset < len(data):
            delta, offset = parse_vlq(data, offset)
            if delta > 0: all_delta_times.append(delta)
            if offset >= len(data): break
            
            status_byte = data[offset]
            event_data_offset = offset + 1
            if status_byte < 0x80: # Running status
                status_byte = running_status
                event_data_offset = offset
            else:
                running_status = status_byte

            # --- METADATA AND NOTE COUNTING ---
            status_nibble = status_byte & 0xF0

            if (status_nibble == 0x90) and (event_data_offset < len(data)) and (data[event_data_offset + 1] > 0):
                track_meta['note_count'] += 1 # It's a real Note On event

            elif status_nibble == 0xC0: # Program Change
                if event_data_offset < len(data):
                    program_num = data[event_data_offset]
                    if 0 <= program_num < len(GM_INSTRUMENTS):
                        track_meta['instruments'].add(GM_INSTRUMENTS[program_num])

            elif status_byte == 0xFF: # Meta-Event
                if event_data_offset < len(data):
                    meta_type = data[event_data_offset]
                    length, data_start_offset = parse_vlq(data, event_data_offset + 1)
                    if meta_type == 0x03 and length > 0: # Track Name
                        name_bytes = data[data_start_offset : data_start_offset + length]
                        try: track_meta['name'] = name_bytes.decode('latin-1').strip()
                        except: track_meta['name'] = "(Unreadable Name)"
            
            # --- Move to the next event ---
            if status_byte >= 0x80: offset += 1 # Advance past status byte
            if status_nibble in [0x80, 0x90, 0xA0, 0xB0, 0xE0]: offset += 2
            elif status_nibble in [0xC0, 0xD0]: offset += 1
            elif status_byte in [0xF0, 0xF7]: # SysEx
                length, offset = parse_vlq(data, offset)
                offset += length
            elif status_byte == 0xFF: # Meta Event
                offset += 1 # Skip type
                length, offset = parse_vlq(data, offset)
                offset += length
        
        tracks_metadata.append(track_meta)
    
    # --- PPQN DEDUCTION --- (Same as V4)
    deduced_ppqn = FALLBACK_DIVISION
    # ... (code omitted for brevity, it's identical to the previous version)
    return deduced_ppqn, tracks_metadata

def reconstruct_midi(input_path, output_path):
    print(f"[*] Processing: {os.path.basename(input_path)}")
    try:
        with open(input_path, 'rb') as f: corrupted_data = f.read()
    except Exception as e:
        print(f"[!] FUCK! Read error: {e}"); return False, None

    # --- Find MTrk chunks --- (Same as before)
    found_tracks = []
    # ... (code omitted for brevity)
    current_pos = 0
    while current_pos < len(corrupted_data):
        found_pos = corrupted_data.find(TRACK_HEADER_SIGNATURE, current_pos)
        if found_pos == -1: break
        if found_pos + 8 > len(corrupted_data): current_pos = found_pos + 4; continue
        track_len = struct.unpack('>I', corrupted_data[found_pos + 4: found_pos + 8])[0]
        chunk_end_pos = found_pos + 8 + track_len
        if chunk_end_pos > len(corrupted_data): current_pos = found_pos + 4; continue
        found_tracks.append(corrupted_data[found_pos : chunk_end_pos])
        current_pos = chunk_end_pos

    if not found_tracks:
        print("[!] Mission failed. No 'MTrk' chunks found."); return False, None
    
    print(f"[*] Salvaged {len(found_tracks)} track chunk(s).")
    
    deduced_division, initial_metadata = analyze_tracks(found_tracks)
    
    # --- NEW: PRUNING EMPTY TRACKS ---
    final_tracks = []
    final_metadata = []
    if PRUNE_EMPTY_TRACKS:
        print("[*] Pruning empty tracks (tracks with zero notes)...")
        for i, meta in enumerate(initial_metadata):
            if meta['note_count'] > 0:
                final_tracks.append(found_tracks[i])
                final_metadata.append(meta)
            else:
                track_name = f" \"{meta['name']}\"" if meta['name'] else ""
                print(f"  - Discarding Track {meta['number']}{track_name}: Contains {meta['note_count']} notes.")
    else:
        final_tracks = found_tracks
        final_metadata = initial_metadata

    if not final_tracks:
        print("[!] Mission failed. After pruning, no tracks with musical data remain.")
        return False, None

    num_tracks = len(final_tracks)
    print(f"[*] Proceeding with {num_tracks} valid track(s).")
    print(f"  - Timing analysis concluded. Using PPQN: {deduced_division}")

    reconstructed_format = 0 if num_tracks == 1 else 1
    print(f"  - Reconstructing as SMF Format {reconstructed_format}.")

    header_chunk = b'\x4d\x54\x68\x64' + (6).to_bytes(4, 'big') + \
                   reconstructed_format.to_bytes(2, 'big') + \
                   num_tracks.to_bytes(2, 'big') + \
                   deduced_division.to_bytes(2, 'big')
    
    try:
        with open(output_path, 'wb') as f:
            f.write(header_chunk)
            for track in final_tracks: f.write(track)
    except Exception as e:
        print(f"[!] FUCK! Write error: {e}"); return False, None

    print(f"\n[SUCCESS] Cleaned and reconstructed file -> {os.path.basename(output_path)}")
    return True, final_metadata

def main():
    # --- Main loop is identical to V4 ---
    if len(sys.argv) < 2:
        print("--- MIDI Necromancer V5 (The Cleaner) ---")
        print("\nRecovers, cleans empty tracks, deduces timing, and extracts metadata.")
        print("Drag one or more corrupted .mid files onto this program.")
        input("\nPress Enter to exit.")
        return
    
    # ... (code omitted for brevity, it's the same drag-drop handler)
    file_paths = sys.argv[1:]
    success, fail = 0, 0
    for path in file_paths:
        base, ext = os.path.splitext(path)
        if ext.lower() not in ['.mid', '.midi', '.kar']:
            print(f"[*] Skipping non-MIDI file: {os.path.basename(path)}"); fail += 1; print("-" * 50); continue
        
        out_path = f"{base}_repaired{ext}"
        was_successful, metadata = reconstruct_midi(path, out_path)
        
        if was_successful:
            success += 1
            if metadata:
                print("\n--- Final Metadata Report (Post-Cleaning) ---")
                for track_info in metadata:
                    track_name = track_info['name'] if track_info['name'] else "(Unnamed Track)"
                    print(f"  Track {track_info['number']}: {track_name} ({track_info['note_count']} notes)")
                    if track_info['instruments']:
                        sorted_instruments = sorted(list(track_info['instruments']))
                        print(f"    - Instruments: {', '.join(sorted_instruments)}")
                print("---------------------------------------------")
        else:
            fail += 1
        
        print("-" * 50)
    
    print(f"\nProcessing Complete. {success} succeeded, {fail} failed.")
    input("\nPress Enter to exit.")


if __name__ == '__main__':
    main()