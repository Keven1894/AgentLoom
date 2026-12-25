"""Reproduce the four-design comparison and the synthetic PEARC check."""
from pathlib import Path
from reader_load import analyze,read,score,words

def load(name):
    return read(Path(__file__).parent/"example"/(name+".json"))

if __name__=="__main__":
    p=load("design.profile")
    print("version  words  sentences  longest  max_new  max_new_40  ready  span")
    for variant in "adbc":
        d=load("design."+variant)
        if variant=="d":
            assert words(d["design"])==words(load("design.a")["design"])
        r=analyze(d,p)
        task=r["tasks"]["control_selection"]
        print(f"{variant:>7} {r['words']:6} {r['sentences']:10} {r['longest']:8} "
              f"{r['peak_sentence_new']:8} {r['peak_window_new']:11} "
              f"{task['ready_word']:6} {task['min_words']:5}")
    print("PEARC synthetic test only")
    print(score(load('draft'),load('pearc.key'),load('pearc.run.fixture')))
