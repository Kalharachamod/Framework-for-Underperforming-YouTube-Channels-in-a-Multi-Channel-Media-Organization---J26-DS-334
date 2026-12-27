// Frozen 17 Dec 2026 development results, aggregated from Trials.md.
export const results = [
  {"name": "Original", "macro": 0.166, "micro": 0.612, "exact": 169, "coverage": 11, "tp": 197, "fp": 104, "fn": 146},
  {"name": "Balanced", "macro": 0.234, "micro": 0.593, "exact": 148, "coverage": 16, "tp": 224, "fp": 188, "fn": 119},
  {"name": "Duplicate control", "macro": 0.239, "micro": 0.61, "exact": 159, "coverage": 16, "tp": 217, "fp": 151, "fn": 126},
  {"name": "Feature augmentation", "macro": 0.236, "micro": 0.605, "exact": 156, "coverage": 16, "tp": 216, "fp": 155, "fn": 127},
  {"name": "Per-target sentiment", "macro": 0.289, "micro": 0.561, "exact": 130, "coverage": 19, "tp": 226, "fp": 236, "fn": 117},
  {"name": "Shared sentiment", "macro": 0.297, "micro": 0.542, "exact": 133, "coverage": 21, "tp": 218, "fp": 244, "fn": 125},
  {"name": "BCE control", "macro": 0.234, "micro": 0.593, "exact": 148, "coverage": 16, "tp": 224, "fp": 188, "fn": 119},
  {"name": "Focal gamma 2", "macro": 0.233, "micro": 0.598, "exact": 152, "coverage": 16, "tp": 219, "fp": 171, "fn": 124},
  {"name": "Spacing control", "macro": 0.232, "micro": 0.601, "exact": 154, "coverage": 16, "tp": 218, "fp": 165, "fn": 125},
  {"name": "Spacing augmentation", "macro": 0.235, "micro": 0.602, "exact": 153, "coverage": 16, "tp": 219, "fp": 166, "fn": 124},
  {"name": "Balanced target + count", "macro": 0.299, "micro": 0.567, "exact": 157, "coverage": 21, "tp": 201, "fp": 165, "fn": 142},
  {"name": "Plain target + count", "macro": 0.228, "micro": 0.553, "exact": 156, "coverage": 16, "tp": 196, "fp": 170, "fn": 147},
  {"name": "XLM-R last layer", "macro": 0.2, "micro": 0.508, "exact": 112, "coverage": 15, "tp": 201, "fp": 248, "fn": 142},
];
