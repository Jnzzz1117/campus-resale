<script setup>
import { onMounted, ref } from "vue";
import { api } from "./http.js";
const health = ref(null);
const error = ref("");
onMounted(async () => {try {health.value = await api("health/");} catch(e) {error.value = e.message;}});
</script>
<template>
  <div class="headline"><h1>运行状态</h1><p class="muted">数据库、缓存与消息进程共同支持商品和订单。</p></div>
  <ElAlert v-if="error" :title="error" type="error" />
  <section v-if="health" class="cards status-cards">
    <article class="panel"><small>数据库</small><h2>{{ health.database === 'mysql' ? 'MySQL' : 'SQLite' }}</h2><p>存储商品和订单</p></article>
    <article class="panel"><small>缓存</small><h2>{{ health.cache === 'redis' ? 'Redis' : '本地模式' }}</h2><p>商品列表查询缓存</p></article>
    <article class="panel"><small>HTTP 接口</small><h2>DRF</h2><a href="/api/v1/schema/">下载 OpenAPI 定义 ↗</a></article>
  </section>
</template>
