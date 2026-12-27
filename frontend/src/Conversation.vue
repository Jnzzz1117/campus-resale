<script setup>
import { computed, onUnmounted, ref, watch } from "vue";
import { useRoute } from "vue-router";
import { api, cookie, dateLabel, loginUrl, session } from "./http.js";
const id = useRoute().params.id;
const order = ref(null);
const text = ref("");
const busy = ref(false);
const sending = ref(false);
const error = ref("");
const live = ref(false);
let socket, reconnect, poll;
let sequence = 0;
let stopped = false;
const seller = computed(() => order.value?.seller_id === session.user?.id);
const held = computed(() => order.value?.payment?.state === "held");
const canPay = computed(() => session.demo && session.user?.id === order.value?.buyer_id &&
  order.value?.state === "reserved" && (!order.value.payment || order.value.payment.state === "pending"));
const paymentLabel = computed(() => {
  if (!order.value) return "";
  if (order.value.state === "completed") return "已完成 · 已放款";
  if (order.value.state === "cancelled") return order.value.payment?.state === "refunded" ? "已取消 · 已退款" : "已取消";
  return held.value ? "已付款 · 平台担保中" : "待支付";
});
const switchDemo = computed(() => session.demo && order.value?.buyer === "拾集买家" && order.value?.seller === "拾集卖家");
async function load() {
  const version = ++sequence;
  const data = await api("orders/" + id + "/");
  if (version === sequence && !stopped) order.value = data;
}
function connect() {
  if (stopped || !order.value) return;
  const protocol = location.protocol === "https:" ? "wss:" : "ws:";
  socket = new WebSocket(protocol + "//" + location.host + "/ws/orders/" + id + "/");
  socket.onmessage = (event) => {
    const value = JSON.parse(event.data);
    if (value.type === "ready") live.value = true;
    if (value.type === "ready" || value.type === "order_changed") load().catch(() => {});
  };
  socket.onclose = () => {
    live.value = false;
    if (!stopped) reconnect = setTimeout(connect, 4000);
  };
}
watch(() => session.user, async (user) => {
  if (!user || poll) return;
  try {
    await load();
    connect();
    poll = setInterval(() => {
      if (!live.value) load().catch(() => {});
    }, 3000);
  } catch(e) { error.value = e.message; }
}, {immediate:true});
onUnmounted(() => { stopped = true; clearTimeout(reconnect); clearInterval(poll); socket?.close(); });

async function send() {
  if (!text.value.trim()) return;
  sending.value = true;
  error.value = "";
  try {
    await api("orders/" + id + "/notes/", {body:{content:text.value}});
    text.value = "";
    await load();
  } catch(e) { error.value = e.message; }
  finally { sending.value = false; }
}
async function pay() {
  busy.value = true;
  error.value = "";
  try {
    await api("orders/" + id + "/payments/", {body: {}});
    await api("orders/" + id + "/pay/", {body: {}});
  } catch(e) { error.value = e.message; }
  finally {
    await load().catch(() => {});
    busy.value = false;
  }
}
async function transition(action) {
  busy.value = true;
  try {
    await api("orders/" + id + "/transition/", {body:{action}});
    await load();
    error.value = "";
  } catch(e) { error.value = e.message; }
  finally { busy.value = false; }
}
</script>
<template>
  <RouterLink class="back" to="/orders/">← 返回我的订单</RouterLink>
  <p v-if="!session.user" class="panel"><a :href="loginUrl('/app/orders/' + id + '/')">登录后查看订单</a></p>
  <ElAlert v-if="error" :title="error" type="error" show-icon />
  <div v-if="order" class="columns chat-grid">
    <article class="panel">
      <div class="spread"><span class="muted">订单 #{{ order.id }}</span><ElTag>{{ order.state_label }}</ElTag></div>
      <h1>{{ order.listing }}</h1>
      <div class="spread chat-head"><h2>交接留言</h2><ElTag :type="live?'success':'info'">{{ live?'实时连接':'定时刷新' }}</ElTag></div>
      <div class="chat" aria-live="polite">
        <p v-if="!order.notes.length" class="muted">还没有留言，先和对方约个面交时间。</p>
        <div v-for="note in order.notes" :key="note.id" class="bubble" :class="{ own:note.author_id === session.user?.id }">
          <small>{{ note.author }} · {{ dateLabel(note.created_at) }}</small><div>{{ note.content }}</div>
        </div>
      </div>
      <form v-if="order.state === 'reserved'" class="stack" @submit.prevent="send">
        <ElInput v-model="text" aria-label="交接留言" type="textarea" :rows="2" maxlength="300" show-word-limit placeholder="例如：17 点图书馆东门见？" />
        <ElButton native-type="submit" type="primary" :loading="sending" :disabled="!text.trim()">发送留言</ElButton>
      </form>
    </article>
    <aside class="panel"><h2>订单详情</h2><span class="amount">¥{{ order.agreed_price }}</span>
      <p>买家 {{ order.buyer }} · 卖家 {{ order.seller }}</p>
      <div class="stack">
        <div class="spread"><strong>担保支付</strong><ElTag :type="held ? 'success' : 'info'">{{ paymentLabel }}</ElTag></div>
        <ElButton v-if="canPay" type="primary" :loading="busy" @click="pay">去支付（演示）</ElButton>
        <p v-if="order.state === 'reserved' && !held" class="muted">
          {{ seller ? '等待买家付款。' : '' }}预订后 {{ session.order_hours }} 小时未付款会自动取消。
        </p>
        <p v-if="held" class="muted">卖家确认交接后放款。取消已付款订单将自动退款。</p>
      </div>
      <ol class="timeline"><li v-for="event in order.events" :key="event.id"><strong>{{ event.label }}</strong><small>{{ event.actor }} · {{ dateLabel(event.created_at) }}</small></li></ol>
      <div v-if="order.state === 'reserved'" class="row gap">
        <ElButton v-if="seller" type="primary" :loading="busy" :disabled="!held" @click="transition('complete')">确认已交接</ElButton>
        <ElButton :loading="busy" @click="transition('cancel')">取消预订</ElButton>
      </div>
      <form v-if="switchDemo" class="demo-switch" :action="'/demo/' + (seller?'buyer':'seller') + '/'" method="post">
        <input type="hidden" name="csrfmiddlewaretoken" :value="cookie('csrftoken')"/>
        <input type="hidden" name="next" :value="'/app/orders/' + id + '/'"/>
        <ElButton native-type="submit">切换到{{ seller?'买家':'卖家' }}视角</ElButton>
      </form>
    </aside>
  </div>
</template>
