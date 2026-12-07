const LoginGate = {
  props: ['onOk'],
  data() {
    return { username: 'cast01', password: 'cast01', err: '', busy: false };
  },
  methods: {
    async submit() {
      this.err = '';
      this.busy = true;
      try {
        const r = await RcApi.login(this.username, this.password);
        RcApi.setToken(r.token);
        this.$emit('ok', r.user);
      } catch (e) {
        this.err = e.message || '登录失败';
      } finally {
        this.busy = false;
      }
    },
  },
  template: `
    <div class="rc-login-box">
      <h1 class="rc-brand">树脂冷铸模具台</h1>
      <p>演示账号 cast01 / cast01</p>
      <div v-if="err" class="rc-flash err">{{ err }}</div>
      <div class="rc-field"><label>工号</label><input v-model="username" /></div>
      <div class="rc-field"><label>口令</label><input type="password" v-model="password" /></div>
      <button class="rc-btn-primary" :disabled="busy" @click="submit">进入控制台</button>
    </div>
  `,
};
