import simplemma
from nltk.stem import WordNetLemmatizer
from nltk.stem.snowball import SnowballStemmer

def test():
    words = [
        "containers",
        "deployments",
        "authorization",
        "garbage",
        "collection",
        "kubernetes",
        "configuring",
        "caching",
        "stemming"
    ]
    
    wnl = WordNetLemmatizer()
    stemmer = SnowballStemmer("english")
    
    print(f"{'Word':<15} | {'WordNet':<15} | {'Snowball':<15} | {'Simplemma':<15}")
    print("-" * 65)
    for word in words:
        w_wnl = wnl.lemmatize(word)
        w_snow = stemmer.stem(word)
        w_simp = simplemma.lemmatize(word, lang="en")
        
        print(f"{word:<15} | {w_wnl:<15} | {w_snow:<15} | {w_simp:<15}")

if __name__ == "__main__":
    test()
