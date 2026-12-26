<script setup>
import { reactive, ref, watch } from "vue";
import { useRoute } from "vue-router";
import { api, session } from "./http.js";
const route = useRoute();
const fields = reactive({ title:"头戴式蓝牙耳机", category:"electronics", condition:"good", sample:"demo" });
const result = ref(null);
const error = ref("");
const busy = ref(false);
async function estimate() {
  busy.value = true;
  error.value = "";
  try { result.value = await api("pricing/?" + new URLSearchParams(fields)); }
  catch(e) { error.value = e.message; result.value = null; }
  finally { busy.value = false; }
}
watch(() => route.query, (query) => {
  if (!query.title) return;
  for (const k of Object.keys(fields)) if (query[k]) fields[k] = query[k];
  estimate();
},{immediate:true});
</script>
<template>
  <div class="headline"><h1>定价参考</h1><p class="muted">查看最近 90 天、同分类同成色的已成交商品。</p></div>
  <div class="columns two">
    <form class="panel stack" @submit.prevent="estimate">
      <h2>比较条件</h2><label>商品名称 <ElInput v-model="fields.title" aria-label="商品名称" maxlength="70" /></label>
      <label>分类 <ElSelect v-model="fields.category" aria-label="分类"><ElOption v-for="(name,key) in session.categories" :key="key" :label="name" :value="key"/></ElSelect></label>
      <label>成色 <ElSelect v-model="fields.condition" aria-label="成色"><ElOption v-for="(name,key) in session.conditions" :key="key" :label="name" :value="key"/></ElSelect></label>
      <label>样本来源 <ElSelect v-model="fields.sample" aria-label="样本来源"><ElOption label="模拟成交" value="demo"/><ElOption label="普通订单" value="real"/></ElSelect></label>
      <ElButton type="primary" native-type="submit" :loading="busy">计算参考价</ElButton>
    </form>
    <aside class="panel"><h2>参考中位价</h2>
      <ElAlert v-if="error" :title="error" type="error" />
      <template v-if="result">
        <div v-if="result.suggestion" class="amount">¥{{ result.suggestion }}</div>
        <p v-else>少于 {{ result.minimum }} 笔相似成交，暂无建议价格。</p>
        <p class="muted">{{ result.demo?'模拟成交':'普通订单' }} · {{ result.samples.length }} 笔相似成交</p>
        <table v-if="result.samples.length"><thead><tr><th>样本</th><th>相似度</th><th>成交价</th></tr></thead>
          <tbody><tr v-for="(sample,i) in result.samples" :key="i"><td>{{ sample.title }}</td><td>{{ sample.similarity }}%</td><td>¥{{ sample.price }}</td></tr></tbody></table>
      </template>
      <p v-else class="muted">填写商品信息后，可以对照相似成交样本。</p>
    </aside>
  </div>
</template>
