const { createApp } = Vue;

createApp({
  components: {
    LoginGate, MetricDashboard, JobsDesk, CureDesk, InventoryDesk, QaDesk, HandbookPanel,
  },
  data() {
    return {
      user: null,
      tab: 'dash',
      tiles: {},
      busyBays: 0,
      lowPails: 0,
      pouredComplete: 0,
      weighUnaligned: 0,
      recon: { pens: [], shadows: [], lanes: [] },
      jobs: [],
      bays: [],
      pails: [],
      samples: [],
      handbook: [],
      molds: [],
      flash: '',
      flashErr: false,
      modal: null,
      pourForm: { job_id: 1, vacuum_kpa: 90, clamp_ok: true },
      claimForm: { job_id: 1, mold_id: 1, lane: 'A' },
      weighForm: { job_id: 1, pour_weight_g: 1850, return_weight_g: 120, basin_scraped: true },
    };
  },
  async mounted() {
    if (RcApi.token) {
      try {
        const me = await RcApi.json('/api/me');
        this.user = me.user;
        await this.refresh();
      } catch (_) {
        RcApi.setToken('');
      }
    }
  },
  methods: {
    onLogin(u) { this.user = u; this.refresh(); },
    logout() { RcApi.setToken(''); this.user = null; },
    async refresh() {
      this.flash = '';
      const m = await RcApi.metrics();
      this.tiles = m.tiles;
      this.busyBays = m.busy_bays;
      this.lowPails = m.low_pails;
      this.pouredComplete = m.poured_complete || 0;
      this.weighUnaligned = m.weigh_unaligned || 0;
      const j = await RcApi.jobs();
      this.jobs = j.items;
      const b = await RcApi.bays();
      this.bays = b.items;
      const p = await RcApi.pails();
      this.pails = p.items;
      const s = await RcApi.samples();
      this.samples = s.items;
      const h = await RcApi.handbook();
      this.handbook = h.sections;
      const molds = await RcApi.molds();
      this.molds = molds.items;
      try {
        const r = await RcApi.weighReconciliation();
        this.recon = r.reconciliation || { pens: [], shadows: [], lanes: [] };
      } catch (_) {
        this.recon = { pens: [], shadows: [], lanes: [] };
      }
    },
    openPour() { this.modal = 'pour'; },
    openClaim() { this.modal = 'claim'; },
    openWeigh() { this.modal = 'weigh'; },
    closeModal() { this.modal = null; },
    async submitPour() {
      try {
        await RcApi.pour(this.pourForm);
        this.flash = '浇注动作已提交';
        this.flashErr = false;
        this.closeModal();
        await this.refresh();
      } catch (e) {
        this.flash = e.message;
        this.flashErr = true;
      }
    },
    async submitClaim() {
      try {
        await RcApi.claimMold(this.claimForm);
        this.flash = '占模成功';
        this.flashErr = false;
        this.closeModal();
        await this.refresh();
      } catch (e) {
        this.flash = e.message;
        this.flashErr = true;
      }
    },
    async submitWeigh() {
      try {
        const body = {
          job_id: Number(this.weighForm.job_id),
          pour_weight_g: Number(this.weighForm.pour_weight_g),
          return_weight_g: Number(this.weighForm.return_weight_g),
          basin_scraped: !!this.weighForm.basin_scraped,
        };
        const r = await RcApi.weighPen(body);
        this.flash = `同笔对齐入账：${r.pen.pen_code}（浇出 ${r.pen.pour_weight_g}g / 回称 ${r.pen.return_weight_g}g）`;
        this.flashErr = false;
        this.closeModal();
        await this.refresh();
      } catch (e) {
        this.flash = '整包打回：' + e.message;
        this.flashErr = true;
      }
    },
    async pairYi(jobId) {
      try {
        const r = await RcApi.weighPair(jobId);
        if (r.promoted === false) {
          this.flash = `该工单已是同笔对齐：${r.pen.pen_code}`;
        } else {
          this.flash = `影子差重已原子升正：${r.pen.pen_code}（${r.pen.pour_weight_g}g / ${r.pen.return_weight_g}g）`;
        }
        this.flashErr = false;
        await this.refresh();
      } catch (e) {
        this.flash = '升正被拒：' + e.message;
        this.flashErr = true;
        await this.refresh();
      }
    },
  },
  template: `
    <div class="rc-shell">
      <login-gate v-if="!user" @ok="onLogin" />
      <template v-else>
        <header class="rc-topbar">
          <div class="rc-brand">树脂冷铸 · {{ user.display_name }}</div>
          <nav class="rc-nav">
            <button :class="{active: tab==='dash'}" @click="tab='dash'">指标台</button>
            <button :class="{active: tab==='jobs'}" @click="tab='jobs'">工单</button>
            <button :class="{active: tab==='cure'}" @click="tab='cure'">固化</button>
            <button :class="{active: tab==='inv'}" @click="tab='inv'">料桶</button>
            <button :class="{active: tab==='qa'}" @click="tab='qa'">硬度</button>
            <button :class="{active: tab==='book'}" @click="tab='book'">须知</button>
            <button class="rc-btn-ghost" @click="logout">退出</button>
          </nav>
        </header>
        <div v-if="flash" :class="['rc-flash', flashErr ? 'err' : 'ok']">{{ flash }}</div>
        <metric-dashboard v-show="tab==='dash'" :tiles="tiles" :busy-bays="busyBays"
          :low-pails="lowPails" :poured-complete="pouredComplete" :weigh-unaligned="weighUnaligned"
          @open-pour="openPour" @open-claim="openClaim" />
        <jobs-desk v-show="tab==='jobs'" :items="jobs"
          @open-weigh="openWeigh" @pair-yi="pairYi" />
        <cure-desk v-show="tab==='cure'" :items="bays" />
        <inventory-desk v-show="tab==='inv'" :items="pails" :recon="recon" />
        <qa-desk v-show="tab==='qa'" :items="samples" />
        <handbook-panel v-show="tab==='book'" :sections="handbook" />
        <div v-if="modal==='pour'" class="rc-modal-backdrop" @click.self="closeModal">
          <div class="rc-modal">
            <h2>开浇注</h2>
            <div class="rc-field"><label>工单ID</label><input type="number" v-model.number="pourForm.job_id" /></div>
            <div class="rc-field"><label>真空 kPa</label><input type="number" v-model.number="pourForm.vacuum_kpa" /></div>
            <div class="rc-field"><label>合模到位</label><input type="checkbox" v-model="pourForm.clamp_ok" /></div>
            <button class="rc-btn-primary" @click="submitPour">确认浇注</button>
            <button class="rc-btn-ghost" @click="closeModal">取消</button>
          </div>
        </div>
        <div v-if="modal==='claim'" class="rc-modal-backdrop" @click.self="closeModal">
          <div class="rc-modal">
            <h2>占模具</h2>
            <div class="rc-field"><label>工单ID</label><input type="number" v-model.number="claimForm.job_id" /></div>
            <div class="rc-field"><label>模具ID</label><input type="number" v-model.number="claimForm.mold_id" /></div>
            <div class="rc-field"><label>车道</label><input v-model="claimForm.lane" /></div>
            <button class="rc-btn-primary" @click="submitClaim">确认占用</button>
            <button class="rc-btn-ghost" @click="closeModal">取消</button>
          </div>
        </div>
        <div v-if="modal==='weigh'" class="rc-modal-backdrop" @click.self="closeModal">
          <div class="rc-modal">
            <h2>同笔称重 · 浇出与刮净回称同一支笔</h2>
            <div class="rc-field"><label>工单ID</label><input type="number" v-model.number="weighForm.job_id" /></div>
            <div class="rc-field"><label>浇出克数（如 1850）</label><input type="number" step="0.1" v-model.number="weighForm.pour_weight_g" /></div>
            <div class="rc-field"><label>余料盆刮净后回称克数（如 120）</label><input type="number" step="0.1" v-model.number="weighForm.return_weight_g" /></div>
            <div class="rc-field"><label><input type="checkbox" v-model="weighForm.basin_scraped" /> 余料盆已刮净，刮下克数即本笔回称</label></div>
            <p class="rc-hint">两数缺一边或对不齐将整包打回，正式重量行零改；分两笔写入不算对齐。</p>
            <button class="rc-btn-primary" @click="submitWeigh">同笔落账</button>
            <button class="rc-btn-ghost" @click="closeModal">取消</button>
          </div>
        </div>
      </template>
    </div>
  `,
}).mount('#app');
