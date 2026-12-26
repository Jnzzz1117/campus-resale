<script setup>
import { reactive, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { api, session } from "./http.js";
import Photo from "./Photo.vue";
const route = useRoute();
const router = useRouter();
const q = ref("");
const result = reactive({ results: [], count: 0, page: 1, pages: 1 });
const busy = ref(true);
const error = ref("");
watch(() => route.query, async (query, previous, onCleanup) => {
  const request = new AbortController();
  onCleanup(() => request.abort());
  q.value = query.q || "";
  busy.value = true;
  error.value = "";
  try {
    const params = new URLSearchParams({ q: q.value, category: query.category || "", sort: query.sort || "recent", page: query.page || "1" });
    Object.assign(result, await api("listings/?" + params, { signal: request.signal }));
  } catch (e) { if (e.name !== "AbortError") error.value = e.message; }
  finally { if (!request.signal.aborted) busy.value = false; }
}, { immediate: true });
function filter(delta) {
  router.push({ path: "/", query: { ...route.query, page: 1, ...delta } });
}
</script>
<template>
  <section class="hero"><div>
    <h1>校园闲置集市</h1><p>淘一件好物，给闲置找个新主人。</p>
    <form class="search" @submit.prevent="filter({q})">
      <ElInput v-model="q" maxlength="70" aria-label="搜索商品" placeholder="搜教材、耳机、羽毛球拍…" clearable />
      <ElButton native-type="submit" type="primary">搜索</ElButton>
    </form>
  </div><img :src="'/static/market/campus.svg'" alt=""></section>
  <section class="toolbar" aria-label="分类和排序">
    <div class="pills">
      <button :class="{ selected: !route.query.category }" @click="filter({category:''})">全部好物</button>
      <button v-for="(name,key) in session.categories" :key="key" :class="{ selected: route.query.category === key }"
        @click="filter({category:key})">{{ name }}</button>
    </div>
    <div class="sort"><span class="muted">共 {{ result.count }} 件</span>
      <ElSelect aria-label="排序方式" :model-value="route.query.sort || 'recent'" @change="sort => filter({sort})">
        <ElOption value="recent" label="最新发布" /><ElOption value="low" label="价格从低到高" /><ElOption value="high" label="价格从高到低" />
      </ElSelect>
    </div>
  </section>
  <ElAlert v-if="error" :title="error" type="error" show-icon />
  <p v-else-if="busy" class="muted" role="status">正在读取商品…</p>
  <div v-else-if="!result.results.length" class="panel">没有符合条件的商品，试试其他关键词。</div>
  <section v-else class="cards" aria-label="在售商品">
    <RouterLink v-for="item in result.results" :key="item.id" class="card" :to="'/goods/' + item.id + '/'">
      <Photo :item="item" /><div class="card-body">
        <div class="spread"><h2>{{ item.title }}</h2><strong>¥{{ Number(item.price) }}</strong></div>
        <div class="spread muted small">{{ item.condition_label }} · {{ item.category_label }}
          <span v-if="item.is_demo">模拟商品</span>
        </div>
      </div>
    </RouterLink>
  </section>
  <ElPagination v-if="result.pages > 1" class="pager" layout="prev, pager, next" :current-page="result.page"
    :page-count="result.pages" @current-change="page => filter({page})"/>
</template>
