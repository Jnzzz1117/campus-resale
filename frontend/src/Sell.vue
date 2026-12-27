<script setup>
import { computed, reactive, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { api, apiStream, dateLabel, loginUrl, session } from "./http.js";
const id = useRoute().params.id;
const router = useRouter();
const draft = ref(null);
const workspace = ref(null);
const manual = ref(false);
const input = reactive({ description:"", photo:null, demo:false });
const fields = reactive({ title:"", category:"", condition:"", description:"", price:"", allow_duplicate:false });
const error = ref("");
const busy = ref(false);
const pending = ref("");
const stages = ref([]);
const instruction = ref("");
const confirmDuplicate = ref(false);
const analysis = computed(() => draft.value?.analysis || {});
const authUrl = computed(() => loginUrl(id ? "/app/sell/" + id + "/" : "/app/sell/"));
function receive(value) {
  if (value.listing) {
    router.replace("/goods/" + value.listing + "/");
    return;
  }
  draft.value = value;
  Object.assign(fields, value.fields, {price:value.analysis.suggestion, allow_duplicate:false});
  confirmDuplicate.value = Boolean(value.analysis.duplicates?.length);
}
watch(() => session.user, async user => {
  if (!user) return;
  try {
    if (id) receive(await api("seller/drafts/" + id + "/"));
    else workspace.value = await api("seller/drafts/");
  } catch(e) { error.value = e.message; }
}, {immediate:true});

async function submit(mode) {
  if (busy.value) return;
  stages.value = [];
  busy.value = true;
  pending.value = mode === "manual" ? "正在发布…" : "正在本机识别商品和查询成交…";
  error.value = "";
  try {
    if (mode === "manual") {
      const body = new FormData();
      for (const key of ["title","category","condition","description","price"]) body.set(key, fields[key]);
      if (input.photo) body.set("photo", input.photo);
      const item = await api("listings/", {body});
      router.push("/goods/" + item.id + "/");
    } else {
      const body = new FormData();
      if (mode === "example") body.set("mode", "example");
      else {
        body.set("description", input.description);
        if (input.demo) body.set("demo", "on");
        if (input.photo) body.set("photo", input.photo);
      }
      const streamed = await apiStream("seller/drafts/stream/", {
        body,
        onEvent(type, data) {
          if (type === "stage") stages.value.push({ name: "识别商品", detail: data.detail, ms: data.ms });
          if (type === "tool") stages.value.push({ name: data.label, detail: data.detail, ms: data.ms });
          if (type === "draft") stages.value.push({ name: "保存草稿", detail: "草稿已保存。" });
          if (type === "done" && data.ok && stages.value.length) {
            stages.value[stages.value.length - 1].detail += " 全流程 " + data.total_ms + " ms。";
          }
        },
      });
      const value = streamed || await api("seller/drafts/", { body });
      router.push("/sell/" + value.id + "/");
    }
  } catch(e) { error.value = e.message; }
  finally { busy.value = false; pending.value = ""; }
}

async function revise() {
  if (busy.value || !instruction.value.trim()) return;
  busy.value = true;
  error.value = "";
  try {
    const enteredPrice = fields.price;
    const result = await api("seller/drafts/" + id + "/revise/", { body: { instruction: instruction.value } });
    receive(result);
    fields.price = enteredPrice;
    instruction.value = "";
  } catch (failure) {
    error.value = failure.message;
  } finally {
    busy.value = false;
  }
}

async function review(action) {
  busy.value = true;
  error.value = "";
  try { receive(await api("seller/drafts/" + id + "/", {body:{...fields,action}})); }
  catch(e) { error.value = e.message; if (e.message.includes("同名")) confirmDuplicate.value = true; }
  finally { busy.value = false; }
}
</script>
<template>
  <div class="headline spread align-start">
    <div v-if="id"><RouterLink class="back" to="/sell/">← 返回智能帮卖</RouterLink><h1>核对发布草稿</h1><p class="muted">确认商品信息和标价后，再把它放到集市。</p></div>
    <div v-else><h1>{{ manual?'手动发布':'智能帮卖' }}</h1><p class="muted">整理商品描述，用相似成交做定价参考。</p></div>
    <ElTag v-if="draft" :type="draft.engine==='model'?'success':'warning'">{{ draft.engine==='model'?'本地 '+session.model:'文字规则 · 降级' }}</ElTag>
    <ElTag v-else-if="workspace" :type="workspace.model_ready?'success':'warning'">{{ workspace.model_ready?'本地模型可用':'模型暂不可用' }}</ElTag>
  </div>
  <p v-if="!session.user" class="panel"><a :href="authUrl">登录后体验智能帮卖</a></p>
  <template v-else>
    <ElAlert v-if="error" :title="error" type="error" show-icon />
    <div v-if="!id && !manual" class="columns">
      <form class="panel stack" @submit.prevent="submit('generate')">
        <h2>添加商品信息</h2>
        <label>商品描述
          <ElInput v-model="input.description" aria-label="商品描述" type="textarea" maxlength="650" :rows="5" show-word-limit
            placeholder="例如，出一副头戴式蓝牙耳机，成色良好，用过一学期，图书馆门口交接。" />
        </label>
        <label class="upload">商品照片 <input type="file" accept="image/jpeg,image/png,image/webp" @change="input.photo=$event.target.files[0] || null"><small>选填 · JPG、PNG、WebP · 最大 5 MB</small></label>
        <label v-if="session.demo" class="check"><input v-model="input.demo" type="checkbox">使用模拟成交</label>
        <ElButton type="primary" native-type="submit" :loading="busy">生成发布草稿</ElButton>
        <span v-if="pending" class="muted" role="status">{{ pending }}</span>
        <ol v-if="stages.length" class="timeline" aria-live="polite">
          <li v-for="(stage, index) in stages" :key="index">
            <strong>{{ stage.name }} <span v-if="stage.ms != null">{{ stage.ms }} ms</span></strong>
            <small>{{ stage.detail }}</small>
          </li>
        </ol>
      </form>
      <aside class="stack">
        <article v-if="session.demo" class="card">
          <div class="product-photo photo-tile" role="img" aria-label="头戴式蓝牙耳机示例"></div>
          <div class="card-body"><h2>试试耳机示例</h2><p>用示例照片、描述和成交样本体验。</p>
            <ElButton :disabled="busy" @click="submit('example')">使用示例</ElButton>
          </div>
        </article>
        <div class="panel"><h2>最近草稿</h2><p v-if="!workspace?.drafts.length" class="muted">暂无待确认草稿。</p>
          <p v-for="item in workspace?.drafts" :key="item.id"><RouterLink :to="'/sell/'+item.id+'/'">{{ item.title || "未命名草稿" }}</RouterLink> <small class="muted">{{ dateLabel(item.created) }}</small></p>
          <ElButton link @click="manual=true; input.photo=null">切换为手动发布 →</ElButton>
        </div>
      </aside>
    </div>
    <div v-else-if="draft || manual" class="columns two">
      <form class="panel stack" @submit.prevent="manual ? submit('manual') : review('publish')">
        <img v-if="draft?.photo" :src="draft.photo" alt="商品草稿照片" class="draft-photo"/>
        <ElAlert v-if="analysis.missing?.length" :title="'请补齐'+analysis.missing.join('、')+'后重新查价。'" type="warning" />
        <label>商品名称 <ElInput v-model="fields.title" aria-label="商品名称" maxlength="70"/></label>
        <div class="fields-inline">
          <label>分类 <ElSelect v-model="fields.category" aria-label="分类"><ElOption v-for="(label,key) in session.categories" :key="key" :label="label" :value="key"/></ElSelect></label>
          <label>成色 <ElSelect v-model="fields.condition" aria-label="成色"><ElOption v-for="(label,key) in session.conditions" :key="key" :label="label" :value="key"/></ElSelect></label>
        </div>
        <label>标价（元） <ElInput v-model="fields.price" aria-label="标价" inputmode="decimal"/></label>
        <label>商品描述 <ElInput v-model="fields.description" aria-label="商品描述" type="textarea" :rows="4" maxlength="800"/></label>
        <label v-if="manual" class="upload">商品照片 <input type="file" accept="image/jpeg,image/png,image/webp" @change="input.photo=$event.target.files[0] || null"></label>
        <label v-if="confirmDuplicate" class="check"><input v-model="fields.allow_duplicate" type="checkbox">确认再发布一件同名商品</label>
        <div class="row gap"><ElButton type="primary" native-type="submit" :loading="busy">确认并公开发布</ElButton>
          <ElButton v-if="!manual" :disabled="busy" @click="review('refresh')">重新查价</ElButton>
          <ElButton v-else :disabled="busy" @click="manual=false; input.photo=null">返回帮卖</ElButton>
        </div>
        <details v-if="draft?.original"><summary>查看原始描述</summary><p class="description">{{ draft.original }}</p></details>
      </form>
      <aside v-if="draft" class="stack">
        <article class="panel stack">
          <h2>继续调整</h2>
          <label>草稿修改要求
            <ElInput v-model="instruction" type="textarea" :rows="3" maxlength="300" show-word-limit
              placeholder="例如，成色其实是九成新，标题改成头戴式降噪耳机" />
          </label>
          <ElButton :disabled="busy || !instruction.trim()" @click="revise">让 AI 调整草稿</ElButton>
          <template v-if="draft.revisions?.length">
            <h3>修订记录</h3>
            <ol class="timeline">
              <li v-for="revision in draft.revisions.slice(-5).reverse()" :key="revision.turn">
                <strong>第 {{ revision.turn }} 轮 · {{ dateLabel(revision.created_at) }}</strong>
                <small>{{ revision.instruction }} · {{ Object.keys(revision.patch).map(key => ({title:"商品名称",category:"分类",condition:"成色",description:"描述"})[key]).join("、") || "无字段改动" }}</small>
              </li>
            </ol>
          </template>
        </article>
        <article class="panel">
          <div class="spread"><h2>参考价格</h2><ElTag :type="draft.demo_samples?'warning':'success'">{{ draft.demo_samples?'模拟成交':'普通订单' }}</ElTag></div>
          <span v-if="analysis.suggestion" class="amount">¥{{ analysis.suggestion }}</span>
          <p v-else>成交证据不足，请自行填写标价。</p>
          <p class="muted">相似成交 {{ analysis.samples?.length || 0 }} 笔</p>
          <table v-if="analysis.samples?.length"><thead><tr><th>商品</th><th>相似度</th><th>成交价</th></tr></thead>
            <tbody><tr v-for="(row,i) in analysis.samples" :key="i"><td>{{ row.title }}<small>{{ row.date }}</small></td><td>{{ row.similarity }}%</td><td>¥{{ row.price }}</td></tr></tbody></table>
        </article>
        <article class="panel"><h2>处理记录</h2><ol class="timeline"><li v-for="event in analysis.events" :key="event.name"><strong>{{ event.name }}</strong><small>{{ event.detail }}</small></li></ol></article>
      </aside>
    </div>
  </template>
</template>
