# keywords.py
from rake_nltk import Rake

def extract_keywords_rake(text):
    """
    Extracts the top 5 keywords or phrases from the given text using RAKE.
    
    Args:
        text (str): The input text to extract keywords from.
        
    Returns:
        list: A list of top 5 keywords or phrases.
    """
    r = Rake(language='arabic')  # Initialize RAKE with Arabic support
    r.extract_keywords_from_text(text)
    keywords = r.get_ranked_phrases()[:5]  # Extract top 5 keywords
    return keywords
