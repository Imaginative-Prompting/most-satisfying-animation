"""Compare native steel passages against the duration of each physical draw."""
import itertools
import numpy as np
from scipy.signal import butter, sosfilt
from scipy.stats import spearmanr
from mix import near, decode, fit_rms, DRAW, TAPE, SR

first = [(DRAW, .85, 1.52), (DRAW, 6.32, 6.98), (DRAW, 8.33, 9.08),
         (DRAW, 16.19, 16.92), (DRAW, 17.90, 18.63), (DRAW, 22.55, 22.94)]
second = [(TAPE, 4.605, 5.67), (TAPE, .575, 1.395), (TAPE, 9.45, 10.145)]
second_cores = [(TAPE, .545, 1.25), (TAPE, 4.70, 5.46), (TAPE, 9.33, 10.00),
                (DRAW, 14.73, 15.20)]


def power(spec):
    clip = fit_rms(near(decode(*spec)), -25).mean(axis=1)
    bands = []
    for lo, hi in [(180, 850), (850, 2800), (2800, 6500), (6500, 14_000)]:
        filtered = sosfilt(butter(2, [lo, hi], fs=SR, btype='bandpass', output='sos'), clip)
        bands.append(np.mean(filtered[:len(filtered) // 48 * 48].reshape(-1, 48) ** 2, axis=1))
    return np.array(bands).T


def compare(specs, overlap, duration, seam_ms=None):
    snippets = [power(spec) for spec in specs]
    ramp = np.linspace(0, np.pi / 2, overlap)[:, None]
    results = []
    for order in itertools.permutations(range(len(snippets))):
        result = snippets[order[0]]
        seams = []
        tone_change = []
        for i in order[1:]:
            following = snippets[i]
            before = result[-overlap:].mean(0)
            after = following[:overlap].mean(0)
            before /= before.sum()
            after /= after.sum()
            tone_change.append(np.sqrt(np.mean((10 * np.log10(before / after)) ** 2)))
            seams.append((len(result) - overlap, len(result)))
            mix = result[-overlap:] * np.cos(ramp)**2 + following[:overlap] * np.sin(ramp)**2
            result = np.vstack([result[:-overlap], mix, following[overlap:]])
        if seam_ms is not None and any(a-70 < seam_ms < b+70 for a,b in seams):
            continue
        frame_count = round(duration * 30)
        power_frame = np.array([result[round(j*1000/30):round((j+1)*1000/30)].sum(1).mean()
                                for j in range(frame_count)])
        u = (np.arange(frame_count) + .5) / frame_count
        speed = 16*u*u*(1-u)**2
        native = 10*np.log10(power_frame+1e-15)
        shape = native + 10*np.log10(speed + 1e-12)
        rho = spearmanr(shape, speed).statistic
        moving = speed > .65
        spread_db = np.percentile(shape[moving], 88) - np.percentile(shape[moving], 12)
        change = np.mean(tone_change)
        # Within the fast part of a single stroke the room should hear a continuous
        # slide. Penalize rewinding to very quiet beginnings and big tone changes.
        score = rho - .014 * spread_db - .010 * change
        results.append((score, rho, spread_db, change, order))
    return sorted(results, reverse=True)


if __name__ == '__main__':
    for name, specs, overlap, duration, seam in [('first', first, 100, 96/30, 1733),
                                               ('second, full takes', second, 120, 67/30, None),
                                               ('second, continuing portions', second_cores, 110, 67/30, None)]:
        print(name)
        for score, rho, spread, change, order in compare(specs, overlap, duration, seam)[:8]:
            print(order, 'native envelope', round(rho,3), 'fast-section dB spread', round(spread,1),
                  'mean join-color change dB', round(change,1))
