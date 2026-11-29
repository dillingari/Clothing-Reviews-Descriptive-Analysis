from pathlib import Path
import hashlib,json,os
import pandas as pd
import plotly.express as px
import streamlit as st
from additional_application_files.analytics import AGE_ORDER,SCENARIOS,validate,scenario,select,summarize,sensitivity,evidence
from additional_application_files.chatbot import explain,describe_error
ROOT=Path(__file__).resolve().parent
st.set_page_config(page_title='Clothing review priorities | Arianna Dilling',layout='wide')
@st.cache_data
def load():
    d=pd.read_csv(ROOT/'clothing_reviews_analysis_ready.csv');validate(d);return d
try: data=load()
except Exception as e: st.error('Dataset validation failed: '+str(e));st.stop()
st.title('Identifying Customer Dissatisfaction Across Clothing Categories')
st.caption('Arianna Dilling · Descriptive analytics · Customer-experience review priorities')
st.info('Scope: reviews of women’s clothing from one anonymous retailer. These voluntary reviews do not represent all customers or retailers. No dates are available, so time trends cannot be assessed.')
st.caption('Fair comparisons: rates appear with review counts and approximate 95% Wilson intervals. Trend has 119 baseline reviews and lower precision than larger departments. Intervals assume independent reviews and do not correct selection bias or repeated-product dependence. Sorted rates are not proof of a definitive ranking.')
def reset():
    # Assign every widget's default explicitly so browser values cannot restore
    # a previously empty selection on the following rerun.
    st.session_state['departments']=sorted(data['Department Name'].unique().tolist())
    st.session_state['classes']=sorted(data['Class Name'].unique().tolist())
    st.session_state['ages']=list(AGE_ORDER)
    st.session_state['scenario']='Baseline'
    st.session_state['minimum']=30
    st.session_state['level']='Department'
    st.session_state['history']=[]
    st.session_state.pop('context_hash',None)
st.sidebar.button('Reset filters',on_click=reset)
level=st.sidebar.radio('Comparison level',['Department','Class'],key='level')
departments=st.sidebar.multiselect('Departments',sorted(data['Department Name'].unique()),default=sorted(data['Department Name'].unique()),key='departments')
options=sorted(data[data['Department Name'].isin(departments)]['Class Name'].unique())
if 'classes' in st.session_state: st.session_state['classes']=[x for x in st.session_state['classes'] if x in options]
classes=st.sidebar.multiselect('Classes within selected departments',options,default=options,key='classes')
ages=st.sidebar.multiselect('Reviewer age groups',AGE_ORDER,default=AGE_ORDER,key='ages')
sc=st.sidebar.selectbox('Data scenario',SCENARIOS,key='scenario')
minimum=st.sidebar.selectbox('Minimum reviews for priority ranking',[30,50],key='minimum')
filtered=select(scenario(data,sc),departments,classes,ages)
filters={'level':level,'departments':departments,'classes':classes,'age_groups':ages,'scenario':sc,'minimum_reviews':minimum}
st.caption('Active filters: '+json.dumps(filters,ensure_ascii=False))
if filtered.empty:st.warning('No reviews match this selection. Choose at least one department, class and age group, or reset filters.');st.stop()
groups=['Department Name'] if level=='Department' else ['Department Name','Class Name']
summary=summarize(filtered,groups,minimum);summary['Category']=summary[groups].agg(' / '.join,axis=1)
byage=summarize(filtered,groups+['Age Group'],minimum);byage['Category']=byage[groups].agg(' / '.join,axis=1)
context=evidence(filtered,filters,level,minimum)
sig=hashlib.sha256(json.dumps(context,sort_keys=True).encode()).hexdigest()
if st.session_state.get('context_hash')!=sig:
    st.session_state['history']=[];st.session_state['context_hash']=sig
A,B,C=st.columns(3)
A.metric('Reviews in selection',f'{len(filtered):,}')
B.metric('Low ratings (1–2 stars)',f'{filtered.Rating.isin([1,2]).mean()*100:.2f}%')
C.metric('Recommended',f'{filtered["Recommended IND"].mean()*100:.2f}%')
def rates(frame,metric,lower,upper,title):
    x=frame.sort_values(metric).copy();x['plus']=x[upper]-x[metric];x['minus']=x[metric]-x[lower]
    fig=px.bar(x,x=metric,y='Category',orientation='h',error_x='plus',error_x_minus='minus',hover_data=['Reviews','Low count','Recommended count','Precision note'],title=title,color_discrete_sequence=['#8E6F3E'])
    fig.update_layout(height=max(360,34*len(x)),xaxis_title='Percent of eligible reviews',yaxis_title='',showlegend=False)
    fig.update_xaxes(range=[0,min(100,max(25,float(x[upper].max())+5))]);return fig

tabs=st.tabs(['Executive Overview','Category Comparisons','Age-Group Analysis','Review Priorities','Methodology and Data Quality','Ask the Data'])
with tabs[0]:
    st.subheader('Decision supported')
    st.write('Help a retail customer-experience manager decide which clothing categories warrant further investigation. Compare low-rating rates, recommendations and patterns within reviewer age groups.')
    st.write('Low-rating percentage = reviews rated 1–2 / valid ratings × 100. Recommendation percentage = recommended reviews / valid recommendation observations × 100.')
    st.write('One row represents a review. Clothing ID identifies an item, not a reviewer. The prepared dataset contains category labels and the outcomes required by all three research questions.')
    high=summary.sort_values('Low %',ascending=False).iloc[0]
    st.write(f"Within the current selection, {high['Category']} has the highest observed low-rating rate: {high['Low %']:.2f}% ({int(high['Low count'])}/{int(high['Valid ratings'])}). Its approximate interval is {high['Low lower']:.2f}%–{high['Low upper']:.2f}%. This is a descriptive observation, not a definitive population ranking.")
with tabs[1]:
    st.plotly_chart(rates(summary,'Low %','Low lower','Low upper','Low-rating percentage with uncertainty'),use_container_width=True)
    st.plotly_chart(rates(summary,'Rec %','Rec lower','Rec upper','Recommendation percentage with uncertainty'),use_container_width=True)
    st.dataframe(summary.round(2),hide_index=True)
    st.download_button('Download current category table',summary.to_csv(index=False).encode(),'category_comparison.csv','text/csv')
with tabs[2]:
    st.write('Missing combinations appear blank. Review counts and below-threshold cells remain visible in the table. Age bands are analyst-defined, not generations.')
    for metric,title in [('Low %','Low-rating percentage by reviewer age'),('Rec %','Recommendation percentage by reviewer age')]:
        wide=byage.pivot(index='Category',columns='Age Group',values=metric).reindex(columns=AGE_ORDER)
        wide=wide[[a for a in AGE_ORDER if a in ages]]
        if not wide.empty:
            fig=px.imshow(wide,aspect='auto',text_auto='.1f',color_continuous_scale='YlOrBr',labels={'color':'Percent'},title=title)
            fig.update_layout(height=max(350,len(wide)*35));st.plotly_chart(fig,use_container_width=True)
    st.dataframe(byage.round(2),hide_index=True)
    st.warning(f'{int((~byage.Eligible).sum())} observed age/category cells fall below n={minimum}. Passing this cutoff does not guarantee precision or comparability.')
    st.download_button('Download current age table',byage.to_csv(index=False).encode(),'age_comparison.csv','text/csv')
with tabs[3]:
    st.write('Use two complementary screens. No weighted score combines them. Percentages flag intensity; low-rating counts show the volume of observed reviews to investigate.')
    eligible=summary[summary.Eligible].copy()
    if eligible.empty:st.info('No categories meet the current minimum review count. Inspect the comparison table cautiously.')
    else:
        st.markdown('**Screen 1: highest observed low-rating percentages**');st.dataframe(eligible.sort_values(['Low %','Reviews'],ascending=False).head(5).round(2),hide_index=True)
        st.markdown('**Screen 2: largest low-rating counts**');st.dataframe(eligible.sort_values('Low count',ascending=False).head(5).round(2),hide_index=True)
    st.write('Before choosing priorities, inspect recommendation rates, age consistency, uncertainty and sensitivity. Review product-level evidence or collect complaint reasons next. No measured cause or financial return follows from these ratings alone.')
with tabs[4]:
    st.write('Baseline: 23,472 reviews. Original dataset: 23,486. Preparation excluded 14 records missing department/class. Missing titles/text remain because structured outcomes are usable. Ratings, recommendations, flags and age boundaries pass validation. The label Initmates remains unchanged.')
    st.write('Baseline flags: 42 participating matching rows (21 extras), 109 reviews aged 80–99, and eight Clothing ID 1119 reviews with Jackets/Outerwear labels. Separate exclusion scenarios test interpretation; they do not establish data errors.')
    st.dataframe(sensitivity(select(data,departments,classes,ages),groups).round(4),hide_index=True)
    for n in [30,50]: st.write(f'With n≥{n}: {int((summary.Reviews>=n).sum())} categories and {int((byage.Reviews>=n).sum())} observed category-age cells remain eligible.')
    st.write('Wilson intervals describe binomial precision under independent reviews. They do not resolve product mix, repeated reviewers, selection bias, confounding or multiple comparisons. Do not use interval overlap alone as a significance test.')
    st.write('Uncertainty method: NIST/SEMATECH e-Handbook, section 7.2.4.1. https://www.itl.nist.gov/div898/handbook/prc/section2/prc241.htm')
with tabs[5]:
    st.write('Ask about the current selection. Python supplies computed results. AI explanations may still misattribute facts; verify them against the tables. Chat resets whenever filters change.')
    try:key=st.secrets.get('GROQ_API_KEY','') or os.environ.get('GROQ_API_KEY','');model=st.secrets.get('GROQ_MODEL','openai/gpt-oss-20b')
    except Exception:key=os.environ.get('GROQ_API_KEY','');model=os.environ.get('GROQ_MODEL','openai/gpt-oss-20b')
    key=str(key).strip();model=str(model).strip()
    if not key:st.info('Chatbot not connected. Add GROQ_API_KEY in Streamlit Secrets. All descriptive analysis remains available.')
    st.caption('Configured model: '+model)
    if st.button('Test Groq connection',disabled=not bool(key)):
        try:
            from groq import Groq
            Groq(api_key=key,timeout=15,max_retries=0).chat.completions.create(model=model,messages=[{'role':'user','content':'Reply OK.'}],max_completion_tokens=8,temperature=0)
            st.success('Groq accepted the key and model. If a full question fails, check request size and rate limits.')
        except Exception as error:
            st.error(describe_error(error))
    if st.button('Clear conversation'):st.session_state['history']=[]
    for item in st.session_state.get('history',[]):
        with st.chat_message(item['role']):st.write(item['content'])
    q=st.chat_input('Example: How should I interpret Trend compared with larger departments?',disabled=not bool(key))
    if q:
        st.session_state['history'].append({'role':'user','content':q})
        with st.chat_message('user'):st.write(q)
        try:
            from groq import Groq
            answer=explain(Groq(api_key=key,timeout=25,max_retries=1),model,context,q)
        except Exception as error:
            answer=describe_error(error)
        st.session_state['history'].append({'role':'assistant','content':answer})
        with st.chat_message('assistant'):st.write(answer)
