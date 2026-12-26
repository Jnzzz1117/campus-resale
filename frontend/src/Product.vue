<script setup>
import { onMounted, ref } from "vue";
import { useRoute, useRouter } from "vue-router";
import { api, session, loginUrl } from "./http.js";
import Photo from "./Photo.vue";
const id = useRoute().params.id;
const router = useRouter();
const item = ref();
const busy = ref(false);
const error = ref("");
async function read() {
  try { item.value = await api("listings/" + id + "/"); } catch (e) { error.value = e.message; }
}
async function reserve() {
  busy.value = true;
  error.value = "";
  try {
    const order = await api("listings/" + id + "/reserve/", {body: {version: item.value.version}});
    router.push("/orders/" + order.id + "/");
  } catch (e) { error.value = e.message; await read(); }
  finally { busy.value = false; }
}
onMounted(read);
</script>
<template>
  <RouterLink class="back" to="/">← 返回集市</RouterLink>
  <ElAlert v-if="error" :title="error" type="error" />
  <div v-if="item" class="columns">
    <article class="panel"><Photo :item="item"/><div class="row gap"><ElTag>{{ item.category_label }}</ElTag><ElTag v-if="item.is_demo" type="warning">模拟商品</ElTag></div>
      <h1>{{ item.title }}</h1><p class="muted">{{ item.condition_label }} · {{ item.seller }} 发布</p><h2>商品描述</h2><p class="description">{{ item.description }}</p>
    </article>
    <aside class="panel">
      <ElTag>{{ item.state_label }}</ElTag><h2 class="amount">¥{{ item.price }}</h2><p>交接方式 · 线下当面交接</p>
      <a v-if="item.state === 'on_sale' && !session.user" class="primary-link" :href="loginUrl('/app/goods/' + id + '/')">登录后预订</a>
      <ElButton v-else-if="item.state === 'on_sale' && session.user?.id !== item.seller_id" type="primary" :loading="busy" @click="reserve">预订这件商品</ElButton>
      <RouterLink v-else-if="session.user?.id === item.seller_id" to="/mine/">查看我的发布</RouterLink>
      <p><RouterLink :to="{path:'/price/', query:{title:item.title, category:item.category, condition:item.condition, sample:item.is_demo?'demo':'real'}}">查看相似成交价 →</RouterLink></p>
    </aside>
  </div>
</template>
