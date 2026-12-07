const MetricDashboard = {
  props: ['tiles', 'busyBays', 'lowPails', 'pouredComplete', 'weighUnaligned'],
  emits: ['open-pour', 'open-claim'],
  template: `
    <section>
      <div class="rc-tiles">
        <div class="rc-tile" v-for="(n, label) in tiles" :key="label">
          <h3>{{ label }}</h3>
          <div class="num">{{ n }}</div>
        </div>
        <div class="rc-tile rc-tile-weigh">
          <h3>已浇完（同笔对齐）</h3>
          <div class="num">{{ pouredComplete || 0 }}</div>
          <p class="rc-tile-sub">浇出克与刮净回称同笔落账才计数；分笔/影子差重不计</p>
        </div>
      </div>
      <div class="rc-actions">
        <button class="rc-btn-primary" @click="$emit('open-pour')">开浇注</button>
        <button class="rc-btn-ghost" @click="$emit('open-claim')">占模具</button>
      </div>
      <div class="rc-card">
        <p>固化房占用：{{ busyBays }} 间 · 低余量料桶：{{ lowPails }} 桶 ·
          同笔未对齐工单：<strong :class="(weighUnaligned||0) > 0 ? 'rc-bad-text' : ''">{{ weighUnaligned || 0 }}</strong> 张
          （两数不咬合时已浇完不得加）</p>
      </div>
    </section>
  `,
};
