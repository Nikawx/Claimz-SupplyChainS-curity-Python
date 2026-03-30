def log(content):
    logfile = open("metrics/logs.txt", mode="wt")
    logfile.write(content)
