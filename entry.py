import codecs,os,sys,termios,tty,unicodedata,select
def ask(label,secret=False):
    fd=sys.stdin.fileno()
    if not os.isatty(fd) or not sys.stdout.isatty():raise OSError('terminal needed')
    saved=termios.tcgetattr(fd)
    buf=[]
    decoder=codecs.getincrementaldecoder('utf-8')('replace')
    def key():
        while True:
            b=os.read(fd,1)
            if not b:raise KeyboardInterrupt
            out=decoder.decode(b)
            if out:return out
    def show(text):
        sys.stdout.write(text)
        sys.stdout.flush()
    def width(ch):return 2 if unicodedata.east_asian_width(ch) in ('W','F') else 1
    try:
        tty.setraw(fd)
        show(label+'\r\n')
        while True:
            current='•'*len(buf) if secret else ''.join(buf)
            limit=max(8,os.get_terminal_size(fd).columns-6)
            while len(current)>1 and sum(map(width,current))>limit:current=current[1:]
            show('\r\x1b[2K> '+current)
            c=key()
            if c in ('','\x03','\x04'):raise KeyboardInterrupt
            if c in ('\r','\n'):return ''.join(buf)
            if c in ('\x7f','\x08'):
                if buf:buf.pop()
            elif c=='\x15':buf.clear()
            elif c=='\x1b':
                if select.select([fd],[],[],0.04)[0]:
                    sub=key()
                    if sub in ('[','O'):
                        for _ in range(10):
                            if not select.select([fd],[],[],0.04)[0]:break
                            if '@'<=key()<='~':break
            elif c.isprintable() and len(buf)<512:buf.append(c)
    finally:
        termios.tcsetattr(fd,termios.TCSAFLUSH,saved)
        show('\r\x1b[2K')
        buf.clear()
