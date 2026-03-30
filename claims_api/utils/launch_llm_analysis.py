from multiprocessing import Process

def launch_llm_analysis(llm, download_dir: str):
    p = Process(target=llm.analyse, args=(download_dir,))
    p.start()
    return p
