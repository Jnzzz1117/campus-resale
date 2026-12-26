<script setup>
import { ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { api, dateLabel, loginUrl, session } from "./http.js";
const router = useRouter();
const route = useRoute();
const orders = ref(null);
const error = ref("");
watch([() => session.user, () => route.query], async ([user, query], prev, onCleanup) => {
  if (!user) return;
  const controller = new AbortController();
  onCleanup(() => controller.abort());
  try {
    const params = new URLSearchParams({role:query.role || "", page:query.page || "1"});
    orders.value = await api("orders/?" + params, {signal:controller.signal});
    error.value = "";
  } catch(e) { if (e.name !== "AbortError") error.value = e.message; }
}, {immediate:true});
</script>
<template>
  <div class="headline"><h1>我的订单</h1><p class="muted">预订后的交接时间可以在订单里实时沟通。</p></div>
  <p v-if="!session.user" class="panel"><a :href="loginUrl('/app/orders/')">登录后查看订单</a></p>
  <template v-else>
    <div class="pills order-tabs">
      <RouterLink v-for="[role,label] in [['','全部'],['buy','我买的'],['sell','我卖的']]" :key="role"
        :class="{selected:(route.query.role || '')===role}" :to="{query:{role}}">{{ label }}</RouterLink>
    </div>
    <ElAlert v-if="error" :title="error" type="error" />
    <div v-if="orders?.results.length" class="panel table-wrap"><table>
      <thead><tr><th>商品</th><th>交易方</th><th>价格</th><th>状态</th><th>预订时间</th></tr></thead>
      <tbody><tr v-for="order in orders.results" :key="order.id">
        <td><RouterLink :to="'/orders/' + order.id + '/'">{{ order.listing }}</RouterLink><small>#{{ order.id }}</small></td>
        <td>{{ order.buyer_id === session.user?.id ? order.seller : order.buyer }}</td>
        <td>¥{{ order.agreed_price }}</td><td><ElTag>{{ order.state_label }}</ElTag></td><td>{{ dateLabel(order.created_at) }}</td>
      </tr></tbody>
    </table></div>
    <p v-else-if="orders" class="panel">没有符合此筛选条件的订单。</p>
    <ElPagination v-if="orders?.pages > 1" class="pager" layout="prev, pager, next"
      :current-page="orders.page" :page-count="orders.pages" @current-change="page => router.push({query:{...route.query,page}})"/>
  </template>
</template>
