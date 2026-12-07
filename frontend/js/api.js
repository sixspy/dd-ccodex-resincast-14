const RcApi = {
  token: localStorage.getItem('rc_token') || '',
  setToken(t) {
    this.token = t || '';
    if (t) localStorage.setItem('rc_token', t);
    else localStorage.removeItem('rc_token');
  },
  headers() {
    return this.token ? { 'X-Token': this.token } : {};
  },
  async json(url, opts = {}) {
    const res = await fetch(url, {
      ...opts,
      headers: { 'Content-Type': 'application/json', ...this.headers(), ...(opts.headers || {}) },
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.error || data.detail || res.statusText);
    return data;
  },
  login(username, password) {
    return this.json('/api/login', { method: 'POST', body: JSON.stringify({ username, password }) });
  },
  metrics() { return this.json('/api/metrics/summary'); },
  jobs(status) {
    const q = status ? `?status=${encodeURIComponent(status)}` : '';
    return this.json('/api/jobs' + q);
  },
  molds() { return this.json('/api/molds'); },
  pails() { return this.json('/api/inventory/pails'); },
  bays() { return this.json('/api/cure/bays'); },
  samples(jobId) {
    const q = jobId ? `?job_id=${jobId}` : '';
    return this.json('/api/qa/samples' + q);
  },
  claimMold(body) {
    return this.json('/api/actions/claim-mold', { method: 'POST', body: JSON.stringify(body) });
  },
  pour(body) {
    return this.json('/api/actions/pour', { method: 'POST', body: JSON.stringify(body) });
  },
  pourWeight(body) {
    return this.json('/api/actions/pour-weight', { method: 'POST', body: JSON.stringify(body) });
  },
  // resincast-14：同笔对齐写口（甲）与分路/升正/对账（乙）
  weighPen(body) {
    return this.json('/api/actions/weigh-pen', { method: 'POST', body: JSON.stringify(body) });
  },
  weighLane(body) {
    return this.json('/api/actions/weigh-lane', { method: 'POST', body: JSON.stringify(body) });
  },
  weighPair(jobId) {
    return this.json('/api/actions/weigh-pair', {
      method: 'POST',
      body: JSON.stringify({ job_id: jobId }),
    });
  },
  weighReconciliation() {
    return this.json('/api/weigh/reconciliation');
  },
  enterCure(body) {
    return this.json('/api/actions/enter-cure', { method: 'POST', body: JSON.stringify(body) });
  },
  draftJob(body) {
    return this.json('/api/jobs/draft', { method: 'POST', body: JSON.stringify(body) });
  },
  handbook() { return this.json('/api/handbook'); },
  openCuts() { return this.json('/api/open-cuts'); },
};
