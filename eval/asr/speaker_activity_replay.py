"""Prediction-only two-threshold activity decoding with bounded alternatives."""


def merge(regions, gap=0):
    output = []
    for start, end in sorted(regions):
        if end <= start:
            continue
        if output and start <= output[-1][1] + gap:
            output[-1] = (output[-1][0], max(end, output[-1][1]))
        else:
            output.append((start, end))
    return output


def decode(high, low, *, extension=None):
    labels = {speaker for _, _, speaker in high}
    result = []
    for speaker in sorted(labels):
        seeds = merge([(a, b) for a, b, s in high if s == speaker])
        support = merge([(a, b) for a, b, s in low if s == speaker])
        accepted = []
        for left, right in support:
            hits = [
                (max(left, a), min(right, b))
                for a, b in seeds
                if min(right, b) > max(left, a)
            ]
            if sum(b - a for a, b in hits) < 100:
                continue
            if extension is None:
                accepted.append((left, right))
            else:
                accepted.extend(
                    (max(left, a - extension), min(right, b + extension))
                    for a, b in hits
                )
        result.extend(
            (a, b, speaker) for a, b in merge(accepted, gap=100) if b - a >= 100
        )
    return sorted(result)


def predictions(row):
    def turns(key):
        return [
            (round(t["start"] * 1000), round(t["end"] * 1000), str(t["speaker"]))
            for t in row["prediction_turns"][key]
        ]

    low = turns("nemotron_standard_040") + turns("nemotron_whole_040")
    mean = turns("nemotron")
    maximum = turns("nemotron_union_045")
    return {
        "activity_mean": decode(mean, low),
        "activity_max": decode(maximum, low),
        "activity_mean_250": decode(mean, low, extension=250),
        "activity_max_250": decode(maximum, low, extension=250),
    }


def check_activity():
    high = [(1000, 2000, "a")]
    low = [(500, 2500, "a"), (3000, 4000, "b")]
    assert decode(high, low) == [(500, 2500, "a")]
    assert decode(high, low, extension=250) == [(750, 2250, "a")]
    assert decode([(1000, 1050, "a")], low) == []
    assert decode([], low) == []
    assert merge([(0, 100), (80, 200), (300, 400)], gap=100) == [(0, 400)]
