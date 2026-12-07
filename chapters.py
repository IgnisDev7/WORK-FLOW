
from pathlib import Path
import csv

# ==========================================
# WORK FLOW - CLASS 12 PCM CHAPTER LIBRARY
# CBSE Academic Session 2026-27
# ==========================================

SUBJECTS = {
    "Physics": [
        "Electric Charges and Fields",
        "Electrostatic Potential and Capacitance",
        "Current Electricity",
        "Moving Charges and Magnetism",
        "Magnetism and Matter",
        "Electromagnetic Induction",
        "Alternating Current",
        "Electromagnetic Waves",
        "Ray Optics and Optical Instruments",
        "Wave Optics",
        "Dual Nature of Radiation and Matter",
        "Atoms",
        "Nuclei",
        "Semiconductor Electronics: Materials, Devices and Simple Circuits"
    ],

    "Chemistry": [
        "Solutions",
        "Electrochemistry",
        "Chemical Kinetics",
        "The d- and f-Block Elements",
        "Coordination Compounds",
        "Haloalkanes and Haloarenes",
        "Alcohols, Phenols and Ethers",
        "Aldehydes, Ketones and Carboxylic Acids",
        "Amines",
        "Biomolecules"
    ],

    "Mathematics": [
        "Relations and Functions",
        "Inverse Trigonometric Functions",
        "Matrices",
        "Determinants",
        "Continuity and Differentiability",
        "Application of Derivatives",
        "Integrals",
        "Application of Integrals",
        "Differential Equations",
        "Vector Algebra",
        "Three Dimensional Geometry",
        "Linear Programming",
        "Probability"
    ]
}

# File for storing chapters added by the user
CUSTOM_FILE = Path(__file__).parent / "custom_chapters.csv"


# ==========================================
# GET SUBJECTS
# ==========================================

def get_subjects():
    """Return all available subjects."""
    return list(SUBJECTS.keys())


# ==========================================
# GET CHAPTERS
# ==========================================

def get_chapters(subject):
    """
    Return default chapters and custom chapters
    for the selected subject.
    """
    chapters = SUBJECTS.get(subject, []).copy()

    if CUSTOM_FILE.exists():
        with open(CUSTOM_FILE, "r", newline="", encoding="utf-8") as file:
            reader = csv.DictReader(file)

            for row in reader:
                if row["Subject"] == subject:
                    name = row["Chapter"].strip()

                    if name and name not in chapters:
                        chapters.append(name)

    return chapters


# ==========================================
# ADD A CUSTOM CHAPTER
# ==========================================

def add_custom_chapter(subject, chapter_name):
    """
    Add a new chapter and save it permanently
    in custom_chapters.csv.
    """

    chapter_name = chapter_name.strip()

    if subject not in SUBJECTS:
        return False, "Invalid subject."

    if not chapter_name:
        return False, "Chapter name cannot be empty."

    if chapter_name in get_chapters(subject):
        return False, "This chapter already exists."

    file_exists = CUSTOM_FILE.exists()

    with open(CUSTOM_FILE, "a", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)

        if not file_exists:
            writer.writerow(["Subject", "Chapter"])

        writer.writerow([subject, chapter_name])

    return True, "Chapter added successfully!"


# ==========================================
# GET COMPLETE CHAPTER LIBRARY
# ==========================================

def get_all_chapters():
    """Return all subjects with their chapters."""

    return {
        subject: get_chapters(subject)
        for subject in SUBJECTS
    }


# ==========================================
# COUNT CHAPTERS
# ==========================================

def get_chapter_count():
    """Return total chapter count."""

    return sum(
        len(get_chapters(subject))
        for subject in SUBJECTS
    )


# ==========================================
# TEST THE CHAPTER LIBRARY
# ==========================================

if __name__ == "__main__":

    print("\n========== WORK FLOW ==========")
    print("CLASS 12 PCM CHAPTER LIBRARY\n")

    for subject in get_subjects():
        print(f"\n{subject.upper()}")

        for number, chapter in enumerate(
            get_chapters(subject), start=1
        ):
            print(f"{number}. {chapter}")

    print("\nTotal Chapters:", get_chapter_count())
