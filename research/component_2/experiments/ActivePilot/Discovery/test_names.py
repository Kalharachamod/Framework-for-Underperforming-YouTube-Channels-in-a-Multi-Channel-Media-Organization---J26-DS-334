from names import index,find,discover
def test():
    p='New show'
    docs={p:{1:'Nimal Perera',2:'Nimal Perera',3:'Nimal Silva',4:'Nimal Silva'}}
    cat=discover({},docs)
    idx=index(cat[p],docs[p])
    assert len(find('Nimal Perera Nimal Silva oni','music',idx))==2
    assert not find('Nimal oni','music',idx)
    assert not find('Nimal Perera ❤️','music',idx)
    assert not find('Nimal Perera genna epa','music',idx)
    assert not find('Nimal Silva oni','music',index([],{}))
if __name__=='__main__':test()
