<script setup>
import { ref, watch } from "vue";
import { api, dateLabel, loginUrl, session } from "./http.js";

const data = ref(null);
const error = ref("");
const labels = { release: "担保放款", refund: "退款", payment: "付款" };
watch(() => session.user, async (user, _, onCleanup) => {
  data.value = null;
  error.value = "";
  if (!user) return;
  const controller = new AbortController();
  onCleanup(() => controller.abort());
  try { data.value = await api("wallet/", {signal: controller.signal}); }
  catch (e) { if (!controller.signal.aborted) error.value = e.message; }
}, {immediate: true});
</script>

<template>
  <RouterLink class="back" to="/mine/">← 返回我的发布</RouterLink>
  <div class="headline"><h1>我的钱包</h1></div>
  <p v-if="!session.user" class="panel"><a :href="loginUrl('/app/wallet/')">登录后查看模拟交易余额</a></p>
  <ElAlert v-if="error" :title="error" type="error" show-icon />
  <template v-if="data">
    <section class="panel">
      <h2>模拟账本余额</h2>
      <p class="amount">¥{{ data.balance }}</p>
      <p class="muted">余额用于演示担保交易流程，不支持提现。</p>
    </section>
    <section class="panel table-wrap">
      <h2>最近入账</h2>
      <p v-if="!data.entries.length" class="muted">暂无入账记录。</p>
      <table v-else>
        <thead><tr><th>类型</th><th>订单</th><th>金额</th><th>时间</th></tr></thead>
        <tbody>
          <tr v-for="entry in data.entries" :key="entry.order_id + ':' + entry.kind">
            <td>{{ labels[entry.kind] || entry.kind }}</td>
            <td><RouterLink :to="'/orders/' + entry.order_id + '/'">{{ entry.order_title }}</RouterLink></td>
            <td>{{ entry.delta }} 元</td>
            <td>{{ dateLabel(entry.created_at) }}</td>
          </tr>
        </tbody>
      </table>
    </section>
  </template>
</template>
