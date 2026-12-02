# Starter deliberately incomplete; replace or use any language.
import json,sys
def solve(x):
    total=x['subtotal']+x['shipping']
    if total>=500000: total=int(total*.9)
    return {'id':x['id'],'total':total}
if __name__=='__main__':
    rows=json.load(open(sys.argv[1])) if len(sys.argv)>1 else json.load(sys.stdin)
    print(json.dumps([solve(x) for x in rows]))
