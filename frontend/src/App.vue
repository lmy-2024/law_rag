<template>
  <el-container class="layout">
    <el-aside width="210px" class="aside">
      <div class="logo">法律 RAG 知识库</div>
      <el-menu :default-active="$route.path" router background-color="#1f2d3d" text-color="#cfd8e3" active-text-color="#409eff">
        <el-menu-item index="/knowledge"><el-icon><Collection /></el-icon>知识库管理</el-menu-item>
        <el-menu-item index="/cases"><el-icon><FolderOpened /></el-icon>案件工作台</el-menu-item>
        <el-menu-item index="/docs"><el-icon><Document /></el-icon>文书生成</el-menu-item>
        <el-menu-item index="/assistant"><el-icon><ChatDotRound /></el-icon>调解助手</el-menu-item>
      </el-menu>
      <div class="aside-foot">私有化部署 · 数据本地存储</div>
    </el-aside>
    <el-container>
      <el-header class="header">{{ $route.meta.title }}</el-header>
      <el-main class="main">
        <!-- keep-alive 缓存页面实例：切页不丢输入/结果，助手流式回答后台继续 -->
        <router-view v-slot="{ Component }">
          <keep-alive>
            <component :is="Component" />
          </keep-alive>
        </router-view>
      </el-main>
    </el-container>
  </el-container>
</template>

<script setup>
import { Collection, FolderOpened, Document, ChatDotRound } from '@element-plus/icons-vue'
</script>

<style>
html, body, #app { height: 100%; margin: 0; }
.layout { height: 100%; }
.aside { background: #1f2d3d; display: flex; flex-direction: column; }
.aside .el-menu { border-right: none; flex: 1; }
.logo { color: #fff; font-weight: 700; font-size: 17px; padding: 18px 16px; }
.aside-foot { color: #7b8a99; font-size: 12px; padding: 12px 16px; }
.header { background: #fff; border-bottom: 1px solid #e4e7ed; font-size: 16px; font-weight: 600; display: flex; align-items: center; }
.main { background: #f5f7fa; }
</style>