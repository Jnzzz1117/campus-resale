<script setup>
import { ref, watch } from "vue";
import { api, loginUrl, session } from "./http.js";
const items = ref(null);
const error = ref("");
async function load(page=1) {
  if (!session.user) return;
  try { items.value = await api("listings/mine/?page="+page); }
  catch(e) { error.value = e.message; }
}
async function change(item) {
  try {
    await api("listings/"+item.id+"/visibility/", {body:{version:item.version, action:item.state==="offline"?"show":"hide"}});
    await load(items.value.page);
  } catch(e) { error.value = e.message; }
}
watch(() => session.user, () => load(), { immediate:true });
</script>
<template>
  <div class="spread headline"><h1>我的发布</h1><div v-if="session.user" class="row gap"><RouterLink to="/wallet/">我的钱包</RouterLink><RouterLink class="primary-link" to="/sell/">发布新商品</RouterLink></div></div>
  <p v-if="!session.user" class="panel"><a :href="loginUrl('/app/mine/')">登录后查看你的商品</a></p>
  <ElAlert v-if="error" :title="error" type="error" />
  <p v-if="items && !items.results.length" class="panel">你还没有发布过商品。</p>
  <div v-if="items?.results.length" class="panel table-wrap">
    <table><thead><tr><th>商品</th><th>标价</th><th>状态</th><th>操作</th></tr></thead>
      <tbody><tr v-for="item in items.results" :key="item.id">
        <td><RouterLink :to="'/goods/'+item.id+'/'">{{ item.title }}</RouterLink></td><td>¥{{ item.price }}</td>
        <td><ElTag>{{ item.state_label }}</ElTag></td>
        <td><ElButton v-if="['offline','on_sale'].includes(item.state)" size="small" @click="change(item)">{{ item.state === 'offline' ? '重新上架' : '下架' }}</ElButton>
        <RouterLink v-else to="/orders/?role=sell">查看订单</RouterLink></td>
      </tr></tbody>
    </table>
  </div>
  <ElPagination v-if="items?.pages > 1" class="pager" layout="prev, pager, next" :current-page="items.page" :page-count="items.pages" @current-change="load"/>
</template>
