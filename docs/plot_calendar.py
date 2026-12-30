"""Regenerate the calendar comparison with Python and Matplotlib."""
import csv
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

root = Path(__file__).resolve().parents[1]
def read(name):
    with (root / 'results' / name).open() as source:
        return list(csv.DictReader(source))

calendar = {r['mode']: r for r in read('standard/means.csv')}
rover = [r for r in read('vehicles/years.csv') if r['mode'] == 'ugv']
fig, axes = plt.subplots(1, 2, figsize=(10, 2.8), sharey=True)
fig.subplots_adjust(left=.135, right=.99, bottom=.17, top=.8, wspace=.12)
for ax, key, other, title in zip(axes, ['gain_kwh','washes'], ['gain_kwh','ugv_rows'],
                                 ['Net recovery (kWh/year)', 'Row washes per year']):
    values = [float(calendar['fixed_'+k][key]) for k in ['30','14','7']]
    values.append(sum(float(r[other]) for r in rover)/len(rover))
    ax.barh(range(4), values, height=.59, color=['#526e89']*3+['#087d70'])
    ax.set_title(title, loc='left', pad=11, weight='bold', fontsize=12, color='#18334a')
    ax.set_xlim(0,max(values)*1.24)
    ax.set_yticks(range(4), ['30 days','14 days','7 days','Adaptive'])
    ax.set_xticks([])
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0, pad=9, colors='#18334a')
    for i,v in enumerate(values):
        ax.text(v+.024*max(values),i,f'{v:,.0f}',va='center',color='#18334a',weight='bold')
axes[0].invert_yaxis()
fig.savefig(root/'docs/figures/calendar.png',dpi=160,bbox_inches='tight',pad_inches=.24)
