import re

def bersihkan_teks(teks):
    teks = str(teks).lower()
    teks = teks.replace('"', ' inch ').replace('\u201d', ' inch ').replace('\u201c', ' inch ')
    teks = re.sub(r"(?<=\d),(?=\d)", ".", teks)      
    teks = re.sub(r"[^a-z0-9/. ]", " ", teks)         
    teks = re.sub(r"(?<=\d)(?=[a-z])", " ", teks)     
    teks = re.sub(r"\s+", " ", teks).strip()          
    return teks
