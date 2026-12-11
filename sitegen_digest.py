Q = chr(34)
CO = '<' + 'code' + '>'
CE = '<' + '/code' + '>'


def _a(href, text):
    return '<a href=' + Q + href + Q + '>' + text + '</a>'


def build_digest(recs, kb, esc, entry_card):
    months = {}
    for r in recs:
        m = (kb.last_verified(r) or str(r.get('created', ''))[:7] or '未知')[:7]
        months.setdefault(m, []).append(r)
    out = ['<h1>月度踩坑总结</h1>',
           '<p class=lead>按最后验证月份把零散条目串起来。这页由 ' + CO + 'kb.py publish' + CE + ' 自动生成，不用手写维护。</p>']
    for m in sorted(months, reverse=True):
        items = months[m]
        sols = [r for r in items if r.get('kind') != 'dead-end']
        deads = [r for r in items if r.get('kind') == 'dead-end']
        out.append('<h2>' + esc(m) + ' · ' + str(len(items)) + ' 条</h2>')
        out.append('<h3>解决了什么 · ' + str(len(sols)) + '</h3>')
        if sols:
            out.append(''.join(entry_card(r) for r in sols))
        else:
            out.append('<div class=card><span class=mut>本月没有 solution。</span></div>')
        out.append('<h3>走不通的路 · ' + str(len(deads)) + '</h3>')
        if deads:
            rows = []
            for r in deads:
                rows.append('<div class=card><b>' + _a('entries/' + esc(r['id']) + '.html', esc(r['title'])) + '</b>'
                            + '<div class=mut><span class=small>改走：' + esc(r.get('instead', '')) + '</span></div></div>')
            out.append(''.join(rows))
        else:
            out.append('<div class=card><span class=mut>本月没有 dead-end。</span></div>')
    all_dead = [r for r in recs if r.get('kind') == 'dead-end']
    out.append('<h2>dead-end 复盘 · 共 ' + str(len(all_dead)) + ' 条</h2>')
    out.append('<p class=mut><span class=small>每季度过一遍，问三个问题：① 结论还成立吗（环境变了没）？② 有没有哪条已经能升级成 solution？③ 哪条已经过时、该标 deprecated？</span></p>')
    lis = []
    for r in all_dead:
        lis.append('<li>' + _a('entries/' + esc(r['id']) + '.html', esc(r['title'])) + ' — 最后验证 ' + esc(kb.last_verified(r) or '未知') + '</li>')
    out.append('<ul>' + ''.join(lis) + '</ul>')
    out.append('<div class=' + Q + 'banner b-info' + Q + '><span class=small>复审入口见 ' + _a('review.html', '待复审清单') + '；重新验证用 ' + CO + 'python3 kb.py verify &lt;id&gt; --result worked' + CE + '。</span></div>')
    return ''.join(out)
