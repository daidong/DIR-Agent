"""Conservative, time-gated boundary stitching; never deduplicate across tracks.

No word timestamps are available. Only a supported suffix/prefix alignment is
removed. Ambiguous boundaries retain both hypotheses for review. The caller keeps
recent segment revisions in memory for replay.
"""
import re
import unicodedata

# Chinese characters are individual tokens, Latin words and numbers are whole
# tokens. Preserve decimal points, signs, percentages and C++/C# distinctions.
TOKEN = re.compile(r'[-+]?\d+(?:[.,]\d+)*%?|[A-Za-z]+(?:[\x27’-][A-Za-z]+)*(?:\+\+|#)?|[^\W_]', re.UNICODE)


def tokens(text, acronyms=frozenset()):
    result = []
    for m in TOKEN.finditer(text):
        raw = m.group()
        # ASR alternates SZ / S Z and SSIM / S S I M. Split only visibly
        # uppercase acronyms, not ordinary words, numbers, signs or C++/C#.
        if re.fullmatch('[A-Z]{2,8}', raw) or raw.casefold() in acronyms:
            result.extend((char.lower(), m.start()+i, m.start()+i+1)
                          for i, char in enumerate(raw))
        else:
            result.append((unicodedata.normalize('NFKC', raw).casefold(), m.start(), m.end()))
    return result


def boundary_match(left, right, overlap_ms):
    """Return raw character cuts (left suffix start, right prefix end).

    Limit the search to a generous speech-rate bound in the actual overlap,
    not the whole transcript. No fuzzy numeric substitution or global dedup.
    """
    acronyms = {m.group().casefold() for text in (left, right) for m in TOKEN.finditer(text)
                if re.fullmatch('[A-Z]{2,8}', m.group())}
    a, b = tokens(left, acronyms), tokens(right, acronyms)
    limit = min(64, int(overlap_ms * 12 / 1000) + 4, len(a), len(b))
    for size in range(limit, 1, -1):
        tail, head = a[-size:], b[:size]
        av, bv = [t[0] for t in tail], [t[0] for t in head]
        evidence = sum(len(t) for t in bv)
        if size < 4 and evidence < 8:
            continue
        exact = av == bv
        # An English word cut at the end of the earlier window can be completed
        # by the later window, but only after a sufficiently strong exact anchor.
        partial = (size >= 3 and av[:-1] == bv[:-1]
                   and re.fullmatch('[a-z]{2,}', av[-1]) is not None
                   and re.fullmatch('[a-z]+', bv[-1]) is not None
                   and bv[-1].startswith(av[-1]) and len(bv[-1]) > len(av[-1])
                   and sum(len(t) for t in av[:-1]) >= 6)
        if exact or partial:
            return tail[0][1], head[-1][2]
    return None


def stitch_segments(segments):
    output, warnings, previous = [], [], {}
    stats = {'version': 'suffix-prefix-v2', 'overlap_boundaries': 0,
             'matched_boundaries': 0, 'review_boundaries': 0}
    for source in sorted(segments, key=lambda s: (s['start_ms'], s['track'], s['id'])):
        current = dict(source)
        prior = previous.get(current['track'])
        if prior is not None and current['start_ms'] < prior['end_ms']:
            stats['overlap_boundaries'] += 1
            overlap = min(prior['end_ms'], current['end_ms']) - current['start_ms']
            # Nested retry windows can be contained within another window.
            # Without word timing, silently deleting those is not justified.
            match = (boundary_match(prior['text'], current['text'], overlap)
                     if current['end_ms'] > prior['end_ms'] else None)
            if match:
                left_cut, right_cut = match
                # Do not leave half a Chinese word at the end of a row, e.g.
                # 然 | 后 or 宏 | 大. When an exact match starts inside a run of
                # letters, retain the earlier rendering and trim the later
                # prefix instead. Partial English matches still prefer later.
                tail = prior['text'][left_cut:]
                head = current['text'][:right_cut]
                exact = ''.join(t[0] for t in tokens(tail)) == ''.join(t[0] for t in tokens(head))
                inside_word = (left_cut > 0 and prior['text'][left_cut-1].isalnum()
                               and prior['text'][left_cut].isalnum())
                if exact and inside_word:
                    remainder = current['text'][right_cut:].lstrip()
                    trimmed = remainder.lstrip('，。！？；、,.!?;:： ')
                    punctuation = remainder[:len(remainder)-len(trimmed)].rstrip()
                    if punctuation and prior['text'][-1:].isalnum():
                        prior['text'] += punctuation
                    current['text'] = trimmed
                else:
                    prior['text'] = prior['text'][:left_cut].rstrip()
                stats['matched_boundaries'] += 1
            else:
                stats['review_boundaries'] += 1
                warnings.append({'code': 'overlap_review',
                                 'message': '相邻片段的交界文字未能可靠对齐，已保留原文，请校对',
                                 'track': current['track'], 'start_ms': current['start_ms'],
                                 'end_ms': min(prior['end_ms'], current['end_ms'])})
        output.append(current)
        if prior is None or current['end_ms'] >= prior['end_ms']:
            previous[current['track']] = current
    return [s for s in output if s['text'].strip()], warnings, stats
