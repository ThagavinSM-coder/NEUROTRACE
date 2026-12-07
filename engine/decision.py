def decision(previous, current):
    return 'Review required' if previous and sum(a != b for a,b in zip(previous,current)) > 0.7 * 8 else 'Normal'
